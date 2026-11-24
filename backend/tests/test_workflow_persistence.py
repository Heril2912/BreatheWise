"""
Deterministic test suite for Assistant Workflow Persistence, Expiry, and Clarification Replies (Phase 2C.1).
"""

import json
import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.models import (
    AssistantClarification,
    AssistantClarificationState,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
)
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
    RawProposedUpdateActivity,
)
from app.ai.service import InterpretationService
from app.ai.workflow_service import WorkflowService
from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.main import app
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityEvent, ActivityStatus, SubjectType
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
    hh = Household(name="Workflow Family", timezone="Asia/Kolkata")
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
# 1. Proposal Persistence & Scoped Retrieval
# -----------------------------------------------------------------------------


def test_interpret_persists_workflow_and_proposal(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawProposeDecision(
            decision="propose",
            operations=[
                RawProposedCreateActivity(
                    operation="create_activity",
                    title="Yoga Session",
                    description="Stretching and breathing",
                    scheduled_date=date(2026, 11, 26),
                    evidence=[{"quote": "Yoga"}],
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
            json={"text": "Add a yoga session for Thursday", "timezone": "Asia/Kolkata"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200
        data = resp.json()

        assert data["result_kind"] == "proposal_preview"
        assert data["status"] == "pending_review"
        workflow_id = uuid.UUID(data["workflow_id"])
        proposal_id = uuid.UUID(data["proposal_id"])

        # Check DB records
        wf = db_session.get(AssistantWorkflow, workflow_id)
        assert wf is not None
        assert wf.status == AssistantWorkflowState.PENDING_PROPOSAL.value
        assert wf.actor_user_id == actor.id
        assert wf.household_id == test_household.id
        assert wf.revision == 1

        prop = db_session.get(AssistantProposal, proposal_id)
        assert prop is not None
        assert prop.workflow_id == wf.id
        assert prop.status == AssistantProposalState.PENDING.value
        assert prop.operation == "create_activity"
        assert prop.proposed_changes["title"] == "Yoga Session"

        # Verify retrieval endpoint
        get_url = f"/api/v1/households/{test_household.id}/assistant/workflows/{workflow_id}"
        get_resp = client.get(get_url)
        assert get_resp.status_code == 200
        get_data = get_resp.json()
        assert get_data["workflow_id"] == str(workflow_id)
        assert get_data["proposal_id"] == str(proposal_id)
        assert get_data["operation"]["title"] == "Yoga Session"
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


# -----------------------------------------------------------------------------
# 2. Clarification Reply Workflow Transition
# -----------------------------------------------------------------------------


def test_clarification_reply_transitions_to_proposal(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    # 1. First turn: user says ambiguous "Move it to eight", model returns clarify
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
        clar_data = resp.json()
        assert clar_data["result_kind"] == "clarify"
        workflow_id = uuid.UUID(clar_data["workflow_id"])
        clarification_id = uuid.UUID(clar_data["clarification_id"])
        revision = clar_data["workflow_revision"]

        # Check clarification in DB
        clar_record = db_session.get(AssistantClarification, clarification_id)
        assert clar_record.status == AssistantClarificationState.PENDING.value

        # 2. Seed an existing activity for update
        act = Activity(
            household_id=test_household.id,
            creator_user_id=actor.id,
            subject_type=SubjectType.ADULT.value,
            subject_user_id=actor.id,
            title="Evening Walk",
            version=1,
        )
        db_session.add(act)
        db_session.commit()
        db_session.refresh(act)

        # 3. Second turn: reply with "The evening walk" -> resolves to update proposal
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            outcome=RawProposeDecision(
                decision="propose",
                operations=[
                    RawProposedUpdateActivity(
                        operation="update_activity",
                        target_activity_id=act.id,
                        raw_time_expression="eight",
                        evidence=[{"quote": "Evening Walk"}],
                    )
                ],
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

        reply_url = f"/api/v1/households/{test_household.id}/assistant/clarifications/reply"
        reply_resp = client.post(
            reply_url,
            json={
                "workflow_id": str(workflow_id),
                "expected_revision": revision,
                "clarification_id": str(clarification_id),
                "reply_text": "The Evening Walk",
            },
            headers={"X-CSRF-Token": csrf_token},
        )
        assert reply_resp.status_code == 200
        prop_data = reply_resp.json()

        assert prop_data["result_kind"] == "proposal_preview"
        assert prop_data["workflow_id"] == str(workflow_id)
        assert prop_data["workflow_revision"] == 2
        assert prop_data["operation"]["target_activity_id"] == str(act.id)

        # Check DB states
        db_session.refresh(clar_record)
        assert clar_record.status == AssistantClarificationState.ANSWERED.value
        assert clar_record.reply_text == "The Evening Walk"

        wf = db_session.get(AssistantWorkflow, workflow_id)
        assert wf.revision == 2
        assert wf.status == AssistantWorkflowState.PENDING_PROPOSAL.value
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)


# -----------------------------------------------------------------------------
# 3. Optimistic Concurrency Conflict on Clarification Reply
# -----------------------------------------------------------------------------


def test_clarification_reply_stale_revision_rejected(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    wf = AssistantWorkflow(
        household_id=test_household.id,
        actor_user_id=actor.id,
        status=AssistantWorkflowState.PENDING_CLARIFICATION.value,
        revision=2,  # Already at revision 2
        initial_text="Schedule a walk",
        timezone="UTC",
        reference_timestamp=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )
    db_session.add(wf)
    db_session.flush()

    clar = AssistantClarification(
        workflow_id=wf.id,
        turn_number=1,
        question="What time?",
        status=AssistantClarificationState.PENDING.value,
        expires_at=datetime.now(UTC) + timedelta(minutes=30),
    )
    db_session.add(clar)
    db_session.commit()

    reply_url = f"/api/v1/households/{test_household.id}/assistant/clarifications/reply"
    # Sending expected_revision=1 (stale)
    reply_resp = client.post(
        reply_url,
        json={
            "workflow_id": str(wf.id),
            "expected_revision": 1,
            "clarification_id": str(clar.id),
            "reply_text": "8 AM",
        },
        headers={"X-CSRF-Token": csrf_token},
    )
    assert reply_resp.status_code == 200
    data = reply_resp.json()
    assert data["result_kind"] == "error"
    assert data["error_code"] == "STALE_WORKFLOW_REVISION"


# -----------------------------------------------------------------------------
# 4. Expiry Enforcement and Purge Retention
# -----------------------------------------------------------------------------


def test_workflow_and_proposal_expiry_enforcement(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    past = datetime.now(UTC) - timedelta(minutes=10)
    wf = AssistantWorkflow(
        household_id=test_household.id,
        actor_user_id=actor.id,
        status=AssistantWorkflowState.PENDING_PROPOSAL.value,
        revision=1,
        initial_text="Add walk",
        timezone="UTC",
        reference_timestamp=past,
        expires_at=past,  # Expired!
    )
    db_session.add(wf)
    db_session.flush()

    prop = AssistantProposal(
        workflow_id=wf.id,
        household_id=test_household.id,
        actor_user_id=actor.id,
        status=AssistantProposalState.PENDING.value,
        operation="create_activity",
        proposed_changes={"title": "Walk"},
        expires_at=past,
    )
    db_session.add(prop)
    db_session.commit()

    # Query endpoint should return EXPIRED error response
    get_url = f"/api/v1/households/{test_household.id}/assistant/workflows/{wf.id}"
    resp = client.get(get_url)
    assert resp.status_code == 200
    data = resp.json()
    assert data["result_kind"] == "error"
    assert data["error_code"] == "EXPIRED"

    # Verify DB status updated to expired
    db_session.refresh(wf)
    assert wf.status == AssistantWorkflowState.EXPIRED.value
    db_session.refresh(prop)
    assert prop.status == AssistantProposalState.EXPIRED.value


def test_purge_expired_records(test_household: Household, auth_actor: tuple[User, str, str], db_session: Session):
    actor, _, _ = auth_actor

    # 1. Very old expired workflow (> 7 days)
    old_time = datetime.now(UTC) - timedelta(days=10)
    old_wf = AssistantWorkflow(
        household_id=test_household.id,
        actor_user_id=actor.id,
        status=AssistantWorkflowState.EXPIRED.value,
        revision=1,
        initial_text="Ancient text",
        timezone="UTC",
        reference_timestamp=old_time,
        expires_at=old_time,
        updated_at=old_time,
    )
    db_session.add(old_wf)

    # 2. Recently expired workflow (within 7 days retention)
    recent_expired = AssistantWorkflow(
        household_id=test_household.id,
        actor_user_id=actor.id,
        status=AssistantWorkflowState.EXPIRED.value,
        revision=1,
        initial_text="Recent text",
        timezone="UTC",
        reference_timestamp=datetime.now(UTC) - timedelta(hours=2),
        expires_at=datetime.now(UTC) - timedelta(hours=1),
        updated_at=datetime.now(UTC) - timedelta(hours=1),
    )
    db_session.add(recent_expired)
    db_session.commit()

    # Purge with 7 days retention
    purged_count = WorkflowService.purge_expired_records(db_session, retention_seconds=7 * 86400)
    assert purged_count == 1

    assert db_session.get(AssistantWorkflow, old_wf.id) is None
    assert db_session.get(AssistantWorkflow, recent_expired.id) is not None


# -----------------------------------------------------------------------------
# 5. New Input Supersedes Prior Workflow
# -----------------------------------------------------------------------------


def test_new_input_supersedes_prior_workflow(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    # Pre-create an active pending workflow
    wf1 = AssistantWorkflow(
        household_id=test_household.id,
        actor_user_id=actor.id,
        status=AssistantWorkflowState.PENDING_PROPOSAL.value,
        revision=1,
        initial_text="First idea",
        timezone="UTC",
        reference_timestamp=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    db_session.add(wf1)
    db_session.commit()

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        outcome=RawProposeDecision(
            decision="propose",
            operations=[
                RawProposedCreateActivity(
                    operation="create_activity",
                    title="Second Idea",
                    scheduled_date=date(2026, 11, 26),
                    evidence=[{"quote": "Second Idea"}],
                )
            ],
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
            json={"text": "Add Second Idea", "timezone": "UTC"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert resp.status_code == 200

        # Verify wf1 was superseded
        db_session.refresh(wf1)
        assert wf1.status == AssistantWorkflowState.SUPERSEDED.value
    finally:
        app.dependency_overrides.pop(get_interpretation_service, None)
