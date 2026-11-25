"""
Focused tests for Phase 6A.2: Finalized conversational turns, automatic saving,
and factual responses.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.models import AssistantProposal, AssistantProposalState
from app.ai.router import get_interpretation_service
from app.ai.schemas import (
    AssistantClarifyResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    CreateActivityPreview,
)
from app.main import app
from app.modules.planner.models import Activity
from app.modules.planner.schemas import SubjectTypeEnum


def _register_and_start_session(
    client: TestClient, email: str
) -> tuple[dict[str, str], str, str, int]:
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "display_name": "Tester"},
    )
    assert res.status_code in (200, 201)
    csrf = client.cookies.get("bw_csrf")
    headers = {"X-CSRF-Token": csrf} if csrf else {}

    hh_res = client.post(
        "/api/v1/households",
        json={"name": "Home", "timezone": "UTC"},
        headers=headers,
    )
    assert hh_res.status_code in (200, 201)
    hh_data = hh_res.json()
    hh_id = hh_data.get("id") or hh_data["household"]["id"]

    sess_res = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions",
        json={"timezone": "UTC", "resume_existing": True},
        headers=headers,
    )
    assert sess_res.status_code == 200
    s = sess_res.json()
    return headers, hh_id, s["conversation_id"], s["revision"]


def _propose_outcome(
    hh_id: str,
    actor_id: str,
    title: str = "Morning walk",
) -> AssistantProposeResponse:
    now = datetime.now(UTC)
    return AssistantProposeResponse(
        workflow_id=uuid.uuid4(),
        workflow_revision=1,
        proposal_id=uuid.uuid4(),
        household_id=uuid.UUID(hh_id),
        actor_user_id=uuid.UUID(actor_id),
        operation=CreateActivityPreview(
            title=title,
            subject_type=SubjectTypeEnum.ADULT,
            scheduled_date=date.today() + timedelta(days=1),
        ),
        assistant_message=f"I can add {title} for tomorrow. Shall I save that?",
        expires_at=now + timedelta(minutes=10),
    )


def test_default_mode_auto_applies_and_idempotent_retry_returns_same_result(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev = _register_and_start_session(
        client, "auto_apply@example.com"
    )
    calls = 0

    async def fake_interpret_user_request(**kwargs):
        nonlocal calls
        calls += 1
        db = kwargs["db"]
        actor, _ = kwargs["auth"]
        from app.ai.models import AssistantWorkflow, AssistantWorkflowState
        from app.modules.planner.schemas import SupportedOperationEnum

        now = datetime.now(UTC)
        wf = AssistantWorkflow(
            household_id=uuid.UUID(hh_id),
            actor_user_id=actor.id,
            status=AssistantWorkflowState.PENDING_PROPOSAL.value,
            revision=1,
            initial_text="Add morning walk tomorrow",
            timezone="UTC",
            reference_timestamp=now,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(wf)
        db.flush()
        prop = AssistantProposal(
            workflow_id=wf.id,
            household_id=uuid.UUID(hh_id),
            actor_user_id=actor.id,
            status=AssistantProposalState.PENDING.value,
            operation=SupportedOperationEnum.CREATE_ACTIVITY.value,
            proposed_changes={
                "title": "Morning walk",
                "subject_type": "adult",
                "scheduled_date": (date.today() + timedelta(days=1)).isoformat(),
            },
            expires_at=now + timedelta(minutes=10),
        )
        db.add(prop)
        db.flush()
        return AssistantProposeResponse(
            workflow_id=wf.id,
            workflow_revision=1,
            proposal_id=prop.id,
            household_id=uuid.UUID(hh_id),
            actor_user_id=actor.id,
            operation=CreateActivityPreview(
                title="Morning walk",
                subject_type=SubjectTypeEnum.ADULT,
                scheduled_date=date.today() + timedelta(days=1),
            ),
            expires_at=now + timedelta(minutes=10),
        )

    import app.ai.router as ai_router

    monkeypatch.setattr(ai_router, "interpret_user_request", fake_interpret_user_request)
    app.dependency_overrides[get_interpretation_service] = lambda: AsyncMock()

    try:
        r1 = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={
                "text": "Add morning walk tomorrow",
                "turn_id": "turn-1",
                "expected_revision": rev,
            },
            headers=headers,
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["result_kind"] == "applied"
        assert d1["applied_activity_id"] is not None
        assert calls == 1

        # Retry with same turn_id -> no second model call, no duplicate activity
        r2 = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={
                "text": "Add morning walk tomorrow",
                "turn_id": "turn-1",
                "expected_revision": rev,
            },
            headers=headers,
        )
        assert r2.status_code == 200
        assert r2.json()["applied_activity_id"] == d1["applied_activity_id"]
        assert calls == 1

        # Reuse turn_id with different text -> 409 Conflict
        r3 = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={
                "text": "Add something else",
                "turn_id": "turn-1",
                "expected_revision": rev,
            },
            headers=headers,
        )
        assert r3.status_code == 409

        activities = db_session.execute(
            select(Activity).where(Activity.household_id == uuid.UUID(hh_id))
        ).scalars().all()
        assert len(activities) == 1
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_confirmation_mode_awaits_approval_then_applies_on_yes(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev = _register_and_start_session(
        client, "confirm_mode@example.com"
    )
    # Turn ask_before_saving ON
    p = client.patch(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/policy",
        json={"ask_before_saving": True, "expected_revision": rev},
        headers=headers,
    )
    assert p.status_code == 200
    rev = p.json()["revision"]

    async def fake_interpret_user_request(**kwargs):
        db = kwargs["db"]
        actor, _ = kwargs["auth"]
        from app.ai.models import AssistantWorkflow, AssistantWorkflowState, Conversation
        from app.modules.planner.schemas import SupportedOperationEnum

        now = datetime.now(UTC)
        wf = AssistantWorkflow(
            household_id=uuid.UUID(hh_id),
            actor_user_id=actor.id,
            status=AssistantWorkflowState.PENDING_PROPOSAL.value,
            revision=1,
            initial_text="Add dentist",
            timezone="UTC",
            reference_timestamp=now,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(wf)
        db.flush()
        prop = AssistantProposal(
            workflow_id=wf.id,
            household_id=uuid.UUID(hh_id),
            actor_user_id=actor.id,
            status=AssistantProposalState.PENDING.value,
            operation=SupportedOperationEnum.CREATE_ACTIVITY.value,
            proposed_changes={
                "title": "Dentist",
                "subject_type": "adult",
                "scheduled_date": (date.today() + timedelta(days=1)).isoformat(),
            },
            expires_at=now + timedelta(minutes=10),
        )
        db.add(prop)
        conv = db.get(Conversation, uuid.UUID(conv_id))
        conv.active_workflow_id = wf.id
        db.flush()
        return AssistantProposeResponse(
            workflow_id=wf.id,
            workflow_revision=1,
            proposal_id=prop.id,
            household_id=uuid.UUID(hh_id),
            actor_user_id=actor.id,
            operation=CreateActivityPreview(
                title="Dentist",
                subject_type=SubjectTypeEnum.ADULT,
                scheduled_date=date.today() + timedelta(days=1),
            ),
            assistant_message="I can add Dentist for tomorrow. Shall I save that?",
            expires_at=now + timedelta(minutes=10),
        )

    import app.ai.router as ai_router

    monkeypatch.setattr(ai_router, "interpret_user_request", fake_interpret_user_request)
    app.dependency_overrides[get_interpretation_service] = lambda: AsyncMock()

    try:
        r1 = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "Add dentist", "turn_id": "t1", "expected_revision": rev},
            headers=headers,
        )
        assert r1.status_code == 200
        assert r1.json()["result_kind"] == "awaiting_confirmation"
        assert r1.json()["applied_activity_id"] is None

        # Confirm with "Yes, save that."
        r2 = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "Yes, save that.", "turn_id": "t2", "expected_revision": rev},
            headers=headers,
        )
        assert r2.status_code == 200
        assert r2.json()["result_kind"] == "applied"
        assert r2.json()["applied_activity_id"] is not None
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_query_clarify_no_action_and_ended_session_conflict(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev = _register_and_start_session(
        client, "query_clarify@example.com"
    )
    import app.ai.router as ai_router

    app.dependency_overrides[get_interpretation_service] = lambda: AsyncMock()
    try:
        async def fake_query(**kwargs):
            return AssistantQueryResponse(
                matching_activities=[],
                total_matches=0,
                is_truncated=False,
                assistant_message="You have no tasks tomorrow.",
            )

        monkeypatch.setattr(ai_router, "interpret_user_request", fake_query)
        rq = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "Which tasks tomorrow?", "turn_id": "tq", "expected_revision": rev},
            headers=headers,
        )
        assert rq.status_code == 200
        assert rq.json()["result_kind"] == "query_result"

        async def fake_no_action(**kwargs):
            return AssistantNoActionResponse(
                reason="Negated request.",
                assistant_message="Okay, I won't cancel your walk.",
            )

        monkeypatch.setattr(ai_router, "interpret_user_request", fake_no_action)
        rn = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "Do not cancel my walk.", "turn_id": "tn", "expected_revision": rev},
            headers=headers,
        )
        assert rn.status_code == 200
        assert rn.json()["result_kind"] == "no_action"

        # End session, then try a turn -> 409 Conflict
        client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/end",
            headers=headers,
        )
        re = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "Add walk", "turn_id": "te", "expected_revision": rev},
            headers=headers,
        )
        assert re.status_code == 409
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_clarification_uses_direct_question_and_reply_routes_without_500(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev = _register_and_start_session(
        client, "clarify_route@example.com"
    )
    import app.ai.router as ai_router
    from app.ai.models import (
        AssistantClarification,
        AssistantClarificationState,
        AssistantWorkflow,
        AssistantWorkflowState,
        Conversation,
    )

    async def fake_clarify(**kwargs):
        db = kwargs["db"]
        actor, _ = kwargs["auth"]
        now = datetime.now(UTC)
        wf = AssistantWorkflow(
            household_id=uuid.UUID(hh_id),
            actor_user_id=actor.id,
            status=AssistantWorkflowState.PENDING_CLARIFICATION.value,
            revision=1,
            initial_text="More days",
            timezone="UTC",
            reference_timestamp=now,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(wf)
        db.flush()
        clar = AssistantClarification(
            workflow_id=wf.id,
            turn_number=1,
            question="Which day would you like to move it to?",
            status=AssistantClarificationState.PENDING.value,
            expires_at=now + timedelta(minutes=10),
        )
        db.add(clar)
        conv = db.get(Conversation, uuid.UUID(conv_id))
        conv.active_workflow_id = wf.id
        db.flush()
        return AssistantClarifyResponse(
            workflow_id=wf.id,
            workflow_revision=1,
            clarification_id=clar.id,
            question="Which day would you like to move it to?",
            assistant_message="The user's message 'more days' is ambiguous and clarification is required.",
            unresolved_fields=["scheduled_date"],
        )

    async def fake_reply_to_clarification(
        *,
        household_id,
        payload,
        auth,
        _,
        db,
        service,
    ):
        assert payload.workflow_id is not None
        assert payload.clarification_id is not None
        return AssistantNoActionResponse(
            reason="Discarded pending clarification.",
            assistant_message="Okay, I won't make any changes.",
        )

    monkeypatch.setattr(ai_router, "interpret_user_request", fake_clarify)
    monkeypatch.setattr(ai_router, "reply_to_clarification", fake_reply_to_clarification)
    app.dependency_overrides[get_interpretation_service] = lambda: AsyncMock()

    try:
        r1 = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "More days", "turn_id": "tc1", "expected_revision": rev},
            headers=headers,
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["result_kind"] == "clarify"
        # Must use direct question, not third-person meta-analysis
        assert d1["display_text"] == "Which day would you like to move it to?"
        assert "The user's message" not in d1["display_text"]

        # Follow-up during PENDING_CLARIFICATION must not 500
        r2 = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "have to remove that", "turn_id": "tc2", "expected_revision": rev},
            headers=headers,
        )
        assert r2.status_code == 200
        assert r2.json()["result_kind"] == "no_action"
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_validation_error_is_sanitized_and_keeps_session_active(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev = _register_and_start_session(
        client, "sanitize_err@example.com"
    )
    import app.ai.router as ai_router
    from app.ai.schemas import AssistantErrorResponse

    async def fake_invalid_output(**kwargs):
        return AssistantErrorResponse(
            error_code="PROVIDER_SCHEMA_ERROR",
            message=(
                "1 validation error for RawQueryDecision\n"
                "query_operation.query_text\n"
                "  String should have at most 500 characters [type=string_too_long]"
            ),
        )

    monkeypatch.setattr(ai_router, "interpret_user_request", fake_invalid_output)
    app.dependency_overrides[get_interpretation_service] = lambda: AsyncMock()

    try:
        r = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
            json={"text": "What do I have?", "turn_id": "te1", "expected_revision": rev},
            headers=headers,
        )
        assert r.status_code == 200
        d = r.json()
        assert d["result_kind"] == "error"
        assert "RawQueryDecision" not in d["display_text"]
        assert "string_too_long" not in d["speakable_text"]

        # Session must remain active
        s = client.get(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}"
        )
        assert s.status_code == 200
        assert s.json()["status"] == "active"
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)
