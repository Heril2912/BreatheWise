"""
Comprehensive deterministic test suite for Assistant Interpretation API & Proposal Previews (Phase 2B.3).
"""

import json
import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.adapter import LMStudioAdapter
from app.ai.router import get_interpretation_service
from app.ai.schemas import (
    CandidateActivitySummary,
    InterpretationContextEnvelope,
    InterpretationDiagnostics,
    InterpretationResultEnvelope,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCreateActivity,
    RawProposedQueryActivities,
    RawProposedUpdateActivity,
    RawQueryDecision,
)
from app.ai.service import InterpretationService
from app.core.config import Settings
from app.main import app
from app.modules.households.models import (
    ChildProfile,
    GuardianRelationship,
    Household,
    Membership,
    PrivacyPreference,
)
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.core.security import (
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_session_token,
)
from app.modules.planner.models import Activity, ActivityEvent, ActivityStatus, SubjectType
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum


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


# -----------------------------------------------------------------------------
# 1. API Endpoint Contract & Authentication Guards
# -----------------------------------------------------------------------------


def test_interpret_unauthenticated_denied(test_household: Household, client: TestClient):
    url = f"/api/v1/households/{test_household.id}/assistant/interpret"
    resp = client.post(url, json={"text": "Add a walk tomorrow"})
    assert resp.status_code == 401


def test_interpret_csrf_validation(test_household: Household, auth_actor: tuple[User, str, str], client: TestClient):
    _, session_token, _ = auth_actor
    url = f"/api/v1/households/{test_household.id}/assistant/interpret"
    client.cookies.set("bw_session", session_token)

    # Missing CSRF
    resp = client.post(url, json={"text": "Add a walk tomorrow"})
    assert resp.status_code == 403


def test_interpret_cross_household_isolation(auth_actor: tuple[User, str, str], db_session: Session, client: TestClient):
    _, session_token, csrf_token = auth_actor
    # Create another household actor is not a member of
    other_hh = Household(name="Other Family", timezone="UTC")
    db_session.add(other_hh)
    db_session.commit()

    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    url = f"/api/v1/households/{other_hh.id}/assistant/interpret"
    resp = client.post(
        url,
        json={"text": "Add a walk tomorrow"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert resp.status_code == 404


# -----------------------------------------------------------------------------
# 2. Proposed Create Activity (Preview with Zero Mutations)
# -----------------------------------------------------------------------------


def test_interpret_propose_create_preview_zero_writes(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    # Mock interpretation service returning a create proposal
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawProposeDecision(
            decision="propose",
            operations=[
                RawProposedCreateActivity(
                    operation=SubjectTypeEnum.ADULT and "create_activity",
                    title="Morning Jog",
                    description="Wear running shoes",
                    location="Central Park",
                    subject_type=SubjectTypeEnum.ADULT,
                    scheduled_date=date(2026, 11, 25),
                    evidence=[{"quote": "Morning Jog"}],
                )
            ],
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=120.0,
            validation_status="VALID",
        ),
    )

    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # Pre-check database activity count
        initial_acts = db_session.query(Activity).count()
        initial_events = db_session.query(ActivityEvent).count()

        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Add Morning Jog tomorrow at Central Park", "timezone": "Asia/Kolkata"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["result_kind"] == "proposal_preview"
        assert data["status"] == "pending_review"
        assert data["review_required"] is True
        assert "proposal_id" in data
        assert "workflow_id" in data
        assert data["household_id"] == str(test_household.id)
        assert data["actor_user_id"] == str(actor.id)
        op = data["operation"]
        assert op["operation"] == "create_activity"
        assert op["title"] == "Morning Jog"
        assert op["scheduled_date"] == "2026-11-25"
        assert op["location"] == "Central Park"

        # Assert zero activity/event database mutations occurred!
        assert db_session.query(Activity).count() == initial_acts
        assert db_session.query(ActivityEvent).count() == initial_events
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


# -----------------------------------------------------------------------------
# 3. Proposed Update Activity (Authoritative Before State & Changes Diff)
# -----------------------------------------------------------------------------


def test_interpret_propose_update_preview(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    # Create an existing activity in the household
    act = Activity(
        household_id=test_household.id,
        creator_user_id=actor.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        title="Walk with Rex",
        description="Old description",
        location="Park",
        status=ActivityStatus.PLANNED.value,
        scheduled_date=date(2026, 11, 24),
        version=1,
    )
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    # Mock interpretation returning update proposal targeting this activity
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawProposeDecision(
            decision="propose",
            operations=[
                RawProposedUpdateActivity(
                    operation="update_activity",
                    target_activity_id=act.id,
                    location="New Riverside Path",
                    clear_fields=["description"],
                    evidence=[{"quote": "Riverside"}],
                )
            ],
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=100.0,
            validation_status="VALID",
        ),
    )

    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Change walk location to New Riverside Path and remove description", "timezone": "UTC"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "proposal_preview"
        op = data["operation"]
        assert op["operation"] == "update_activity"
        assert op["target_activity_id"] == str(act.id)
        assert op["target_version"] == 1
        assert op["before_state"]["location"] == "Park"
        assert op["before_state"]["description"] == "Old description"
        assert op["proposed_changes"]["location"] == "New Riverside Path"
        assert op["proposed_changes"]["description"] is None
        assert "description" in op["clear_fields"]

        # Verify activity in DB remains untouched
        db_session.refresh(act)
        assert act.version == 1
        assert act.location == "Park"
        assert act.description == "Old description"
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


# -----------------------------------------------------------------------------
# 4. Stale Version Mid-Inference Conflict Detection
# -----------------------------------------------------------------------------


def test_interpret_stale_version_conflict_rejected(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    act = Activity(
        household_id=test_household.id,
        creator_user_id=actor.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        title="Walk with Rex",
        version=1,
    )
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    # Simulate: activity gets updated in DB between candidate retrieval and validation
    async def mock_interpret(context: InterpretationContextEnvelope, **_kwargs):
        # Mutate version in DB while inference was running
        inner_act = db_session.get(Activity, act.id)
        inner_act.version = 2
        db_session.commit()

        return InterpretationResultEnvelope(
            outcome=RawProposeDecision(
                decision="propose",
                operations=[
                    RawProposedUpdateActivity(
                        operation="update_activity",
                        target_activity_id=act.id,
                        title="New Title",
                        evidence=[{"quote": "New Title"}],
                    )
                ],
            ),
            is_valid=True,
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v1",
                schema_version="2026-11-24.v1",
                model="qwen/qwen3-4b-2507",
                duration_ms=100.0,
                validation_status="VALID",
            ),
        )

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.side_effect = mock_interpret

    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Change walk to New Title", "timezone": "UTC"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "error"
        assert data["error_code"] == "STALE_CONTEXT"
        assert "modified during interpretation" in data["message"]
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


# -----------------------------------------------------------------------------
# 5. Clarify, Query, and No Action Responses
# -----------------------------------------------------------------------------


def test_interpret_clarify_response(
    test_household: Household, auth_actor: tuple[User, str, str], client: TestClient
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawClarifyDecision(
            decision="clarify",
            question="Which activity would you like to move to eight?",
            candidate_activity_ids=[],
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=50.0,
            validation_status="VALID",
        ),
    )

    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "Move it to eight", "timezone": "UTC"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "clarify"
        assert data["question"] == "Which activity would you like to move to eight?"
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_interpret_query_response(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    # Seed an activity matching query date
    act = Activity(
        household_id=test_household.id,
        creator_user_id=actor.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        title="Doctor Appointment",
        status=ActivityStatus.PLANNED.value,
        scheduled_date=date(2026, 11, 26),
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawQueryDecision(
            decision="query",
            query_operation=RawProposedQueryActivities(
                operation="query_activities",
                target_date=date(2026, 11, 26),
                evidence=[{"quote": "doctor"}],
            ),
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=60.0,
            validation_status="VALID",
        ),
    )

    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        url = f"/api/v1/households/{test_household.id}/assistant/interpret"
        resp = client.post(
            url,
            json={"text": "When is my doctor appointment?", "timezone": "UTC"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "query_result"
        assert len(data["matching_activities"]) == 1
        assert data["matching_activities"][0]["title"] == "Doctor Appointment"
        assert data["total_matches"] == 1
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


def test_interpret_no_action_response(
    test_household: Household, auth_actor: tuple[User, str, str], client: TestClient
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawNoActionDecision(
            decision="no_action",
            reason="User expressed negation: 'Do not cancel my walk'.",
        ),
        is_valid=True,
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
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
            json={"text": "Do not cancel my walk tomorrow", "timezone": "UTC"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["result_kind"] == "no_action"
        assert "negation" in data["reason"]
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


# -----------------------------------------------------------------------------
# 6. Candidate Authorization Filter Verification
# -----------------------------------------------------------------------------


def test_candidate_retrieval_excludes_unauthorized_records(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session
):
    actor, _, _ = auth_actor

    # 1. Other adult's private activity
    other_user = User(
        email="other@example.com",
        normalized_email="other@example.com",
        password_hash="hash",
        display_name="Other Member",
    )
    db_session.add(other_user)
    db_session.flush()

    other_mem = Membership(
        household_id=test_household.id,
        user_id=other_user.id,
        role="member",
        status="active",
    )
    db_session.add(other_mem)
    db_session.flush()

    other_act = Activity(
        household_id=test_household.id,
        creator_user_id=other_user.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=other_user.id,
        title="Other Adult Private Secret",
        scheduled_date=date(2026, 11, 25),
        version=1,
    )
    db_session.add(other_act)

    # 2. Child profile for which actor is NOT a guardian
    child = ChildProfile(
        household_id=test_household.id,
        display_name="Little Jimmy",
        age_group="child",
    )
    db_session.add(child)
    db_session.flush()

    child_act = Activity(
        household_id=test_household.id,
        creator_user_id=other_user.id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=child.id,
        title="Jimmy Inaccessible Therapy",
        scheduled_date=date(2026, 11, 25),
        version=1,
    )
    db_session.add(child_act)

    # 3. Actor's own activity
    actor_act = Activity(
        household_id=test_household.id,
        creator_user_id=actor.id,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        title="Actor Legitimate Run",
        scheduled_date=date(2026, 11, 25),
        version=1,
    )
    db_session.add(actor_act)
    db_session.commit()

    from app.ai.candidate_retrieval import CandidateRetrievalService

    retrieval = CandidateRetrievalService.retrieve_permitted_candidates(
        db=db_session,
        household_id=test_household.id,
        actor_id=actor.id,
        user_text="Find my schedule tomorrow",
        request_date=date(2026, 11, 24),
    )

    candidate_ids = {c.id for c in retrieval.candidates}
    assert actor_act.id in candidate_ids
    assert other_act.id not in candidate_ids
    assert child_act.id not in candidate_ids
