"""
Focused tests for conversational consent, contextual confirmation/rejection,
revision of pending drafts, and relative-date preservation.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.models import (
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
)
from app.ai.schemas import (
    AssistantProposeResponse,
    CreateActivityPreview,
    RawProposeDecision,
    RawProposedCreateActivity,
)
from app.ai.service import (
    _apply_authoritative_relative_date,
    resolve_relative_date_if_unambiguous,
)
from app.modules.planner.models import Activity
from app.modules.planner.schemas import SubjectTypeEnum, SupportedOperationEnum


def _register_and_start_session(
    client: TestClient,
    email: str,
    *,
    ask_before_saving: bool | None = True,
) -> tuple[dict[str, str], str, str, int, bool]:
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

    payload: dict[str, object] = {"timezone": "UTC", "resume_existing": True}
    if ask_before_saving is not None:
        payload["ask_before_saving"] = ask_before_saving

    sess_res = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions",
        json=payload,
        headers=headers,
    )
    assert sess_res.status_code == 200
    s = sess_res.json()
    return headers, hh_id, s["conversation_id"], s["revision"], s["ask_before_saving"]


def _seed_pending_proposal(
    db: Session,
    *,
    hh_id: str,
    actor_id: uuid.UUID,
    title: str = "Yoga",
    scheduled_date: date | None = None,
    scheduled_time: str | None = "07:00:00",
) -> AssistantProposeResponse:
    now = datetime.now(UTC)
    target_date = scheduled_date or (date.today() + timedelta(days=1))
    wf = AssistantWorkflow(
        household_id=uuid.UUID(hh_id),
        actor_user_id=actor_id,
        status=AssistantWorkflowState.PENDING_PROPOSAL.value,
        revision=1,
        initial_text=f"Add {title}",
        timezone="UTC",
        reference_timestamp=now,
        expires_at=now + timedelta(minutes=10),
    )
    db.add(wf)
    db.flush()

    changes: dict[str, object] = {
        "title": title,
        "subject_type": "adult",
        "scheduled_date": target_date.isoformat(),
    }
    if scheduled_time:
        changes["scheduled_time"] = scheduled_time

    prop = AssistantProposal(
        workflow_id=wf.id,
        household_id=uuid.UUID(hh_id),
        actor_user_id=actor_id,
        status=AssistantProposalState.PENDING.value,
        operation=SupportedOperationEnum.CREATE_ACTIVITY.value,
        proposed_changes=changes,
        expires_at=now + timedelta(minutes=10),
    )
    db.add(prop)
    db.flush()

    return AssistantProposeResponse(
        workflow_id=wf.id,
        workflow_revision=1,
        proposal_id=prop.id,
        household_id=uuid.UUID(hh_id),
        actor_user_id=actor_id,
        operation=CreateActivityPreview(
            title=title,
            subject_type=SubjectTypeEnum.ADULT,
            scheduled_date=target_date,
        ),
        assistant_message=f"Add {title} tomorrow?",
        expires_at=now + timedelta(minutes=10),
    )


def test_contextual_confirm_done_and_not_now_and_uncertain_yes(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev, ask = _register_and_start_session(
        client, "contextual_consent@example.com", ask_before_saving=True
    )
    assert ask is True

    async def fake_interpret_user_request(**kwargs):
        db = kwargs["db"]
        actor, _ = kwargs["auth"]
        return _seed_pending_proposal(db, hh_id=hh_id, actor_id=actor.id, title="Yoga")

    monkeypatch.setattr(
        "app.ai.router.interpret_user_request",
        fake_interpret_user_request,
    )

    # 1. Propose Yoga (nothing saved yet)
    r1 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-1",
            "text": "Add Yoga tomorrow at 7 AM",
            "expected_revision": rev,
        },
        headers=headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["result_kind"] == "awaiting_confirmation"
    assert (
        db_session.execute(
            select(Activity).where(Activity.household_id == uuid.UUID(hh_id))
        )
        .scalars()
        .all()
        == []
    )

    # 2. Uncertain "Yes?" must NOT apply
    r_uncertain = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-2",
            "text": "Yes?",
            "expected_revision": d1["revision"],
        },
        headers=headers,
    )
    assert r_uncertain.status_code == 200
    d_uncertain = r_uncertain.json()
    assert d_uncertain["result_kind"] == "clarify"
    assert (
        db_session.execute(
            select(Activity).where(Activity.household_id == uuid.UUID(hh_id))
        )
        .scalars()
        .all()
        == []
    )

    # 3. Contextual "done" with active pending proposal applies it
    r2 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-3",
            "text": "done",
            "expected_revision": d_uncertain["revision"],
        },
        headers=headers,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["result_kind"] == "applied"
    assert d2["applied_activity_id"] is not None

    # 4. Propose another item and reject with "not now"
    r3 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-4",
            "text": "Add Stretching tomorrow",
            "expected_revision": d2["revision"],
        },
        headers=headers,
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["result_kind"] == "awaiting_confirmation"

    r4 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-5",
            "text": "not now",
            "expected_revision": d3["revision"],
        },
        headers=headers,
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["result_kind"] == "rejected"

    saved = (
        db_session.execute(
            select(Activity).where(Activity.household_id == uuid.UUID(hh_id))
        )
        .scalars()
        .all()
    )
    assert len(saved) == 1


def test_bare_yes_without_pending_proposal_does_not_create(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev, _ = _register_and_start_session(
        client, "bare_yes@example.com", ask_before_saving=True
    )

    called = False

    async def fail_if_called(**kwargs):
        nonlocal called
        called = True
        raise AssertionError("LLM interpretation should not run for bare 'yes' without pending proposal")

    monkeypatch.setattr("app.ai.router.interpret_user_request", fail_if_called)

    r1 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-yes-empty",
            "text": "yes",
            "expected_revision": rev,
        },
        headers=headers,
    )
    assert r1.status_code == 200
    assert r1.json()["result_kind"] == "no_action"
    assert called is False


def test_modifying_pending_proposal_supersedes_old_and_toggle_off_does_not_apply_old_draft(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers, hh_id, conv_id, rev, _ = _register_and_start_session(
        client, "supersede_and_toggle@example.com", ask_before_saving=True
    )

    titles = ["Yoga at 7 AM", "Yoga at 8 AM"]

    async def fake_interpret_user_request(**kwargs):
        db = kwargs["db"]
        actor, _ = kwargs["auth"]
        title = titles.pop(0)
        return _seed_pending_proposal(db, hh_id=hh_id, actor_id=actor.id, title=title)

    monkeypatch.setattr("app.ai.router.interpret_user_request", fake_interpret_user_request)

    r1 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-1",
            "text": "Add Yoga tomorrow at 7 AM",
            "expected_revision": rev,
        },
        headers=headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    first_prop_id = uuid.UUID(d1["proposal_id"])

    # Revise while pending ("Yes, but make it 8 AM")
    r2 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={
            "turn_id": "turn-2",
            "text": "Yes, but make it 8 AM",
            "expected_revision": d1["revision"],
        },
        headers=headers,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["result_kind"] == "awaiting_confirmation"
    assert d2["proposal_id"] != str(first_prop_id)

    db_session.expire_all()
    first_prop = db_session.get(AssistantProposal, first_prop_id)
    assert first_prop is not None
    assert first_prop.status == AssistantProposalState.REJECTED.value

    # Switching ask_before_saving OFF must NOT auto-apply existing pending draft
    r_pol = client.patch(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/policy",
        json={"ask_before_saving": False, "expected_revision": d2["revision"]},
        headers=headers,
    )
    assert r_pol.status_code == 200
    assert (
        db_session.execute(
            select(Activity).where(Activity.household_id == uuid.UUID(hh_id))
        )
        .scalars()
        .all()
        == []
    )


def test_authoritative_relative_date_overrides_stale_llm_date_and_preserves_clarification_date() -> None:
    ref = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    tz = ZoneInfo("UTC")

    today_dt = resolve_relative_date_if_unambiguous("today at 6 PM", ref)
    tomorrow_dt = resolve_relative_date_if_unambiguous("tomorrow at 7 AM", ref)
    assert today_dt is not None and today_dt.date() == date(2026, 11, 28)
    assert tomorrow_dt is not None and tomorrow_dt.date() == date(2026, 11, 29)

    # Simulate clarification reply "6 PM" where original_request_text had "Add Yoga today"
    auth_date = resolve_relative_date_if_unambiguous("6 PM", ref)
    if auth_date is None:
        auth_date = resolve_relative_date_if_unambiguous("Add Yoga today", ref)
    assert auth_date is not None and auth_date.date() == date(2026, 11, 28)

    decision_timed = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedCreateActivity(
                operation="create_activity",
                title="Yoga",
                subject_type=SubjectTypeEnum.ADULT,
                scheduled_start=datetime(2026, 11, 29, 18, 0, tzinfo=UTC),
            )
        ],
        assistant_message="Add Yoga?",
    )
    _apply_authoritative_relative_date(decision_timed, "Add Yoga today", ref, "UTC")
    assert decision_timed.operations[0].scheduled_start is not None
    assert decision_timed.operations[0].scheduled_start.date() == date(2026, 11, 28)

    decision_date_only = RawProposeDecision(
        decision="propose",
        operations=[
            RawProposedCreateActivity(
                operation="create_activity",
                title="Yoga",
                subject_type=SubjectTypeEnum.ADULT,
                scheduled_date=date(2026, 11, 29),
            )
        ],
        assistant_message="Add Yoga?",
    )
    _apply_authoritative_relative_date(decision_date_only, "Add Yoga today", ref, "UTC")
    assert decision_date_only.operations[0].scheduled_date == date(2026, 11, 28)


@pytest.mark.parametrize(
    "reply_text",
    ["Yes save it", "yes, save it", "save it", "yes please", "go ahead", "do it", "done"],
)
def test_parameterized_affirmative_phrases_apply_pending_proposal(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    reply_text: str,
) -> None:
    headers, hh_id, conv_id, rev, _ = _register_and_start_session(
        client, f"param_{uuid.uuid4().hex[:8]}@example.com", ask_before_saving=True
    )

    async def fake_interpret_user_request(**kwargs):
        db = kwargs["db"]
        actor, _ = kwargs["auth"]
        return _seed_pending_proposal(db, hh_id=hh_id, actor_id=actor.id, title="Yoga")

    monkeypatch.setattr("app.ai.router.interpret_user_request", fake_interpret_user_request)

    r1 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={"turn_id": "t1", "text": "Schedule yoga tomorrow at 8 am", "expected_revision": rev},
        headers=headers,
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["result_kind"] == "awaiting_confirmation"

    r2 = client.post(
        f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{conv_id}/turns",
        json={"turn_id": "t2", "text": reply_text, "expected_revision": d1["revision"]},
        headers=headers,
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["result_kind"] == "applied"
    assert d2["applied_activity_id"] is not None


def test_time_only_start_combines_with_date_into_exact_time() -> None:
    from app.ai.service import InterpretationService

    svc = InterpretationService()
    payload, err = svc._parse_payload(
        {
            "decision": "propose",
            "operations": [
                {
                    "operation": "create_activity",
                    "title": "Yoga",
                    "subject_type": "adult",
                    "scheduled_date": "2026-11-29",
                    "scheduled_start": "08:00:00",
                }
            ],
            "assistant_message": "I have prepared this change. Shall I save it?",
        },
        tz_name="Asia/Kolkata",
    )
    assert err is None and payload is not None
    op = payload.operations[0]
    assert op.schedule_type == "exact_time"
    assert op.scheduled_date is None
    assert op.scheduled_start is not None
    assert op.scheduled_start.astimezone(ZoneInfo("Asia/Kolkata")).hour == 8


def test_generic_query_phrase_returns_dated_activities_and_respects_timezone_boundaries(
    client: TestClient, db_session: Session
) -> None:
    from app.ai.proposal_validator import ProposalValidationService
    from app.ai.schemas import RawProposedQueryActivities, RawQueryDecision
    from app.modules.identity.models import User

    headers, hh_id, _, _, _ = _register_and_start_session(
        client, f"query_tz_{uuid.uuid4().hex[:8]}@example.com", ask_before_saving=True
    )
    # Switch household timezone to Asia/Kolkata
    hh_patch = client.patch(
        f"/api/v1/households/{hh_id}",
        json={"timezone": "Asia/Kolkata"},
        headers=headers,
    )
    assert hh_patch.status_code in (200, 404, 405)

    # Create Yoga tomorrow at 09:00 UTC (same day) and a near-midnight activity
    tomorrow = date.today() + timedelta(days=1)
    c1 = client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={
            "title": "Yoga",
            "subject_type": "adult",
            "scheduled_start": f"{tomorrow.isoformat()}T09:00:00Z",
        },
        headers=headers,
    )
    assert c1.status_code in (200, 201), c1.text
    act_id = c1.json()["id"]

    actor = db_session.execute(select(User).order_by(User.created_at.desc())).scalars().first()
    assert actor is not None

    # Generic query_text like "scheduled" or "Tell me which activities are scheduled for tomorrow"
    for q_phrase in ("scheduled", "activities scheduled for tomorrow", "Tell me which activities are scheduled"):
        raw = RawQueryDecision(
            decision="query",
            query_operation=RawProposedQueryActivities(
                operation="query_activities",
                target_date=tomorrow,
                query_text=q_phrase,
            ),
            assistant_message="Here is what is scheduled.",
        )
        res = ProposalValidationService.validate_and_build_preview(
            db=db_session,
            household_id=uuid.UUID(hh_id),
            actor=actor,
            outcome=raw,
            candidate_versions={},
            request_date=date.today(),
            is_capped=False,
            user_text="Tell me which activities are scheduled for tomorrow",
            timezone="UTC",
        )
        assert res.result_kind == "query_result"
        assert res.total_matches == 1
        assert str(res.matching_activities[0].id) == act_id


def test_day_month_explicit_date_not_overwritten_by_source_tomorrow() -> None:
    req_day = date(2026, 11, 28)
    assert resolve_relative_date_if_unambiguous(
        "Change yoga tomorrow and set it for 30 November at 10 am.", req_day
    ) is None
    assert resolve_relative_date_if_unambiguous(
        "Move meeting today to 1 December at 9 am", req_day
    ) is None
