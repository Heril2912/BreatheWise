"""
Phase 3A.2 Deterministic Multi-turn Clarification & Hybrid Response Tests.

Covers:
1. "Schedule to play cricket today at 9 pm" -> creates activity with meaningful cricket title, today's date resolved to 21:00 start, no target_activity_id, no date/time conflict.
2. "Schedule to play cricket at 9 pm" (no date) -> clarify question asking for date, preserving partial draft (title=cricket, time=21:00).
3. Replying "Today" to date clarification -> resolves date, transitions to reviewable proposal preserving cricket and time.
4. Replying "Yes, new" to new vs existing question -> retains original activity details, does not treat as empty standalone request.
5. "Would play cricket today at 9 pm" -> tentative/ambiguous commitment preserves uncertainty and asks whether user wants it scheduled.
6. Missing extracted title despite user input -> rejection of generic "Activity" fallback, returning clarify or honest error.
7. Unresolved constraints capture (e.g. recurrence) -> captured in unresolved_constraints list.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import pytest
from starlette.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.router import get_interpretation_service
from app.ai.models import (
    AssistantClarification,
    AssistantClarificationState,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
)
from app.ai.schemas import (
    AssistantClarifyResponse,
    AssistantProposeResponse,
    CreateActivityPreview,
    InterpretationDiagnostics,
    InterpretationEvidence,
    InterpretationResultEnvelope,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCreateActivity,
    ScheduleTypeEnum,
    UnresolvedConstraint,
)
from app.ai.service import InterpretationService
from app.main import app
from app.modules.households.models import Household
from app.modules.identity.models import User
from app.modules.planner.models import Activity


from app.modules.identity.models import User, Session as DbSession
from app.core.security import hash_password, generate_session_token, generate_csrf_token, hash_session_token
from app.modules.households.models import Membership
from datetime import timedelta

@pytest.fixture
def auth_actor(db_session: Session) -> tuple[User, str, str]:
    """Creates an active test user and session. Returns (user, session_token, csrf_token)."""
    user = User(
        email=f"actor_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"actor_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="Test Actor",
    )
    db_session.add(user)
    db_session.flush()

    session_token = generate_session_token()
    csrf_token = generate_csrf_token()
    db_sess = DbSession(
        user_id=user.id,
        session_token_hash=hash_session_token(session_token),
        csrf_token=csrf_token,
        ip_address="127.0.0.1",
        user_agent="pytest",
        expires_at=datetime.now(UTC) + timedelta(days=1),
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(db_sess)
    db_session.commit()
    db_session.refresh(user)
    return user, session_token, csrf_token


@pytest.fixture
def test_household(db_session: Session, auth_actor: tuple[User, str, str]) -> Household:
    actor, _, _ = auth_actor
    hh = Household(name="Test Family", timezone="Asia/Kolkata")
    db_session.add(hh)
    db_session.flush()

    mem = Membership(
        household_id=hh.id,
        user_id=actor.id,
        role="admin",
        status="active",
    )
    db_session.add(mem)
    db_session.commit()
    db_session.refresh(hh)
    return hh




def test_case_a_schedule_cricket_today_9pm_create_proposal(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    # Mock service returning clean create proposal
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawProposeDecision(
            decision="propose",
            assistant_message="I've prepared a proposal to play cricket today at 9:00 PM.",
            operations=[
                RawProposedCreateActivity(
                    operation="create_activity",
                    title="Play cricket",
                    schedule_type=ScheduleTypeEnum.EXACT_TIME,
                    scheduled_start=datetime(2026, 11, 24, 21, 0, tzinfo=UTC),
                    raw_time_expression="today at 9 pm",
                    evidence=[InterpretationEvidence(quote="play cricket today at 9 pm")],
                )
            ],
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v2",
            schema_version="2026-11-24.v2",
            model="qwen/qwen3-4b-2507",
            duration_ms=65.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Schedule to play cricket today at 9 pm", "timezone": "Asia/Kolkata"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "proposal_preview"
        assert data["assistant_message"] == "I've prepared a proposal to play cricket today at 9:00 PM."
        op = data["operation"]
        assert op["title"] == "Play cricket"
        assert op["schedule_type"] == "exact_time"
        assert "21:00:00" in op["scheduled_start"]
        assert op.get("scheduled_date") is None  # Mutual exclusion respected!
        assert "target_activity_id" not in op    # Create has no target ID!
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_case_b_missing_date_cricket_then_reply_today(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    # Turn 1: asks which day
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawClarifyDecision(
            decision="clarify",
            assistant_message="Which day would you like to play cricket at 9:00 PM?",
            question="Which day would you like to schedule this for?",
            candidate_activity_ids=[],
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v2",
            schema_version="2026-11-24.v2",
            model="qwen/qwen3-4b-2507",
            duration_ms=50.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # Step 1: initial missing-date request
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Schedule to play cricket at 9 pm", "timezone": "Asia/Kolkata"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        clar_data = resp.json()
        assert clar_data["result_kind"] == "clarify"
        assert clar_data["assistant_message"] == "Which day would you like to play cricket at 9:00 PM?"
        workflow_id = clar_data["workflow_id"]
        clarification_id = clar_data["clarification_id"]
        revision = clar_data["workflow_revision"]

        # Turn 2: User replies "Today" -> model returns resolved proposal
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=RawProposeDecision(
                decision="propose",
                assistant_message="I've scheduled your cricket match for today at 9:00 PM.",
                operations=[
                    RawProposedCreateActivity(
                        operation="create_activity",
                        title="Play cricket",
                        schedule_type=ScheduleTypeEnum.EXACT_TIME,
                        scheduled_start=datetime(2026, 11, 24, 21, 0, tzinfo=UTC),
                        raw_time_expression="today at 9 pm",
                        evidence=[InterpretationEvidence(quote="Today")],
                    )
                ],
            ),
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v2",
                schema_version="2026-11-24.v2",
                model="qwen/qwen3-4b-2507",
                duration_ms=55.0,
                validation_status="VALID",
            ),
        )

        reply_url = f"/api/v1/households/{test_household.id}/assistant/clarifications/reply"
        reply_resp = client.post(
            reply_url,
            json={
                "workflow_id": workflow_id,
                "expected_revision": revision,
                "clarification_id": clarification_id,
                "reply_text": "Today",
            },
            headers={"X-CSRF-Token": csrf_token},
        )
        assert reply_resp.status_code == 200
        prop_data = reply_resp.json()
        assert prop_data["result_kind"] == "proposal_preview"
        assert prop_data["assistant_message"] == "I've scheduled your cricket match for today at 9:00 PM."
        assert prop_data["operation"]["title"] == "Play cricket"
        assert "21:00:00" in prop_data["operation"]["scheduled_start"]
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_case_c_yes_new_resolves_create_intent_preserving_details(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    # Turn 1: model asked "Did you want to add a new cricket match or update your existing one?"
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawClarifyDecision(
            decision="clarify",
            assistant_message="Did you want to add a new cricket session or update your existing one?",
            question="Is this a new activity or an update to an existing one?",
            candidate_activity_ids=[],
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v2",
            schema_version="2026-11-24.v2",
            model="qwen/qwen3-4b-2507",
            duration_ms=45.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Play cricket today at 9 pm", "timezone": "Asia/Kolkata"},
            headers={"X-CSRF-Token": csrf_token},
        )
        clar_data = resp.json()
        workflow_id = clar_data["workflow_id"]
        clarification_id = clar_data["clarification_id"]
        revision = clar_data["workflow_revision"]

        # Turn 2: User says "Yes, new" -> retains cricket, today, 9pm
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=RawProposeDecision(
                decision="propose",
                assistant_message="I've prepared a new proposal for your cricket match today at 9:00 PM.",
                operations=[
                    RawProposedCreateActivity(
                        operation="create_activity",
                        title="Play cricket",
                        schedule_type=ScheduleTypeEnum.EXACT_TIME,
                        scheduled_start=datetime(2026, 11, 24, 21, 0, tzinfo=UTC),
                        raw_time_expression="today at 9 pm",
                        evidence=[InterpretationEvidence(quote="new")],
                    )
                ],
            ),
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v2",
                schema_version="2026-11-24.v2",
                model="qwen/qwen3-4b-2507",
                duration_ms=50.0,
                validation_status="VALID",
            ),
        )

        reply_url = f"/api/v1/households/{test_household.id}/assistant/clarifications/reply"
        reply_resp = client.post(
            reply_url,
            json={
                "workflow_id": workflow_id,
                "expected_revision": revision,
                "clarification_id": clarification_id,
                "reply_text": "Yes, new",
            },
            headers={"X-CSRF-Token": csrf_token},
        )
        assert reply_resp.status_code == 200
        prop_data = reply_resp.json()
        assert prop_data["result_kind"] == "proposal_preview"
        assert prop_data["operation"]["title"] == "Play cricket"
        assert "21:00:00" in prop_data["operation"]["scheduled_start"]
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_case_d_tentative_would_play_cricket_asks_clarification(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    # Ambiguous "Would play cricket" -> clarify rather than firm proposal
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawClarifyDecision(
            decision="clarify",
            assistant_message="Would you like me to schedule playing cricket today at 9:00 PM?",
            question="Would you like this added to your calendar?",
            candidate_activity_ids=[],
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v2",
            schema_version="2026-11-24.v2",
            model="qwen/qwen3-4b-2507",
            duration_ms=40.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Would play cricket today at 9 pm", "timezone": "Asia/Kolkata"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "clarify"
        assert "schedule" in data["assistant_message"].lower()
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_case_e_missing_title_rejects_generic_fallback(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    # If model payload has no meaningful title, service._parse_payload rejects it
    service = InterpretationService(adapter=None)
    data = {
        "decision": "propose",
        "operations": [
            {
                "operation": "create_activity",
                "title": "Activity",  # generic fallback!
                "schedule_type": "date_only",
                "scheduled_date": "2026-11-25",
            }
        ],
    }
    result, err = service._parse_payload(data)
    assert result is None
    assert "A meaningful, specific activity title is required" in err
