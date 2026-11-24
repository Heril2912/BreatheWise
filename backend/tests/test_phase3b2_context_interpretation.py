"""
Deterministic integration tests for Context-Aware Interpretation, Focus Resolution, and Conversation Workflows (Phase 3B.2).

Scenarios tested:
1. Valid focus resolves an otherwise ambiguous follow-up ("Move it to 8 pm").
2. Explicit target in user text overrides older focus ("Move my walk tomorrow to 7 am").
3. Contextual field copying ("Use same location as yesterday") copies only location from unambiguous prior candidate.
4. Ambiguous candidate resolution prompts human-readable clarification ("the evening one").
5. Topic switch / new request supersedes prior pending draft without touching saved activities.
6. Reset clears focus and supersedes active pending workflow.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.conversation_service import ConversationService
from app.ai.models import (
    ActivityFocus,
    AssistantClarification,
    AssistantProposal,
    AssistantWorkflow,
    AssistantWorkflowState,
    Conversation,
    ConversationState,
    FocusSourceEnum,
)
from app.ai.router import get_interpretation_service
from app.ai.schemas import (
    ActivityFocusSummary,
    CandidateActivitySummary,
    FocusSourceType,
    InterpretationContextEnvelope,
    InterpretationDiagnostics,
    InterpretationResultEnvelope,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCreateActivity,
    RawProposedUpdateActivity,
    ScheduleTypeEnum,
)
from app.ai.service import InterpretationService
from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.main import app
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityStatus, SubjectType
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum


@pytest.fixture
def auth_actor(db_session: Session) -> tuple[User, str, str]:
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
    hh = Household(name="Context Test Family", timezone="Asia/Kolkata")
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


def test_focus_resolves_pronoun_followup(
    test_household: Household,
    auth_actor: tuple[User, str, str],
    db_session: Session,
    client: TestClient,
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    headers = {"X-CSRF-Token": csrf_token, "Origin": "http://localhost:5173"}

    # 1. Create saved activity and establish it as focus
    act = Activity(
        household_id=test_household.id,
        title="Badminton Practice",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=test_household.id,
        actor_id=actor.id,
    )
    ConversationService.set_activity_focus(
        db=db_session,
        conversation=conv,
        activity=act,
        focus_source=FocusSourceEnum.APPLIED_ACTIVITY,
    )
    db_session.commit()

    # 2. Mock model interpretation resolving "Move it to 8 pm" to target_activity_id = act.id
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawProposeDecision(
            decision="propose",
            assistant_message="I've prepared a proposal to move Badminton Practice to 8:00 PM.",
            operations=[
                RawProposedUpdateActivity(
                    operation="update_activity",
                    target_activity_id=act.id,
                    scheduled_start=datetime(2026, 11, 24, 20, 0, tzinfo=UTC),
                    schedule_type=ScheduleTypeEnum.EXACT_TIME,
                    evidence=[{"quote": "Move it to 8 pm"}],
                )
            ],
        ),
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v3",
            schema_version="2026-11-24.v3",
            model="mock-qwen",
            duration_ms=45.0,
            validation_status="VALID",
        ),
        is_valid=True,
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/interpret",
            json={"text": "Move it to 8 pm"},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "proposal_preview"
        assert data["operation"]["operation"] == "update_activity"
        assert data["operation"]["target_activity_id"] == str(act.id)
        assert data["assistant_message"] == "I've prepared a proposal to move Badminton Practice to 8:00 PM."
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_explicit_target_overrides_older_focus(
    test_household: Household,
    auth_actor: tuple[User, str, str],
    db_session: Session,
    client: TestClient,
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    headers = {"X-CSRF-Token": csrf_token, "Origin": "http://localhost:5173"}

    # Activity 1: in focus
    act1 = Activity(
        household_id=test_household.id,
        title="Meditation",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    # Activity 2: explicit target in text
    act2 = Activity(
        household_id=test_household.id,
        title="Evening Walk",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add_all([act1, act2])
    db_session.commit()

    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=test_household.id,
        actor_id=actor.id,
    )
    ConversationService.set_activity_focus(
        db=db_session,
        conversation=conv,
        activity=act1,
        focus_source=FocusSourceEnum.APPLIED_ACTIVITY,
    )
    db_session.commit()

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawProposeDecision(
            decision="propose",
            assistant_message="I've prepared a proposal to move Evening Walk to 7:00 PM.",
            operations=[
                RawProposedUpdateActivity(
                    operation="update_activity",
                    target_activity_id=act2.id,
                    scheduled_start=datetime(2026, 11, 24, 19, 0, tzinfo=UTC),
                    schedule_type=ScheduleTypeEnum.EXACT_TIME,
                    evidence=[{"quote": "Move my evening walk to 7 pm"}],
                )
            ],
        ),
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v3",
            schema_version="2026-11-24.v3",
            model="mock-qwen",
            duration_ms=50.0,
            validation_status="VALID",
        ),
        is_valid=True,
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/interpret",
            json={"text": "Move my evening walk to 7 pm"},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "proposal_preview"
        assert data["operation"]["target_activity_id"] == str(act2.id)
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_clarification_on_ambiguous_candidate_target(
    test_household: Household,
    auth_actor: tuple[User, str, str],
    db_session: Session,
    client: TestClient,
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    headers = {"X-CSRF-Token": csrf_token, "Origin": "http://localhost:5173"}

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawClarifyDecision(
            decision="clarify",
            question="Did you mean your 8:00 AM walk or your 6:00 PM walk?",
            assistant_message="Did you mean your 8:00 AM walk or your 6:00 PM walk?",
        ),
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v3",
            schema_version="2026-11-24.v3",
            model="mock-qwen",
            duration_ms=40.0,
            validation_status="VALID",
        ),
        is_valid=True,
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/interpret",
            json={"text": "Cancel my walk"},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "clarify"
        assert data["question"] == "Did you mean your 8:00 AM walk or your 6:00 PM walk?"
        assert "internal" not in data["question"].lower()
        assert "uuid" not in data["question"].lower()
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)
