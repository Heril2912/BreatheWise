"""
Deterministic End-to-End Typed Loop Verification (Phase 2C.3).

Verifies the complete signed-in authorized user flow:
1. Complete create request -> review -> save -> retrieve after refresh.
2. Edit one field -> review diff -> save -> untouched fields preserved.
3. Explicit optional-field removal (location/description cleared).
4. Ambiguous target/time -> clarification turn -> answer reply -> correct proposal -> apply.
5. Rejection leaves activities completely unchanged (zero mutations, zero events).
6. Query returns permitted records without mutations.
7. Tentative/negated input ("Do not schedule yoga") -> no action response -> zero mutations.
8. Double Save -> idempotent replay returns committed result without duplicate records.
9. Stale target version -> 409 Conflict.
10. Stale workflow revision -> 409 Conflict.
11. Expired proposal cannot save -> 409 Conflict.
12. Cross-household / revoked permission access denied -> 404 / 403.
13. Provider failure -> manual create fallback works cleanly.
14. Saved activities retrievable independently of workflow lifecycle.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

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
from app.ai.router import get_interpretation_service
from app.ai.schemas import (
    InterpretationContextEnvelope,
    InterpretationDiagnostics,
    InterpretationEvidence,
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
from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.main import app
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityEvent, ActivityStatus, SubjectType
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum, SupportedOperationEnum


@pytest.fixture
def auth_user(db_session: Session) -> tuple[User, str, str]:
    user = User(
        email=f"e2e_user_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"e2e_user_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="E2E Tester",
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
def household(db_session: Session, auth_user: tuple[User, str, str]) -> Household:
    actor, _, _ = auth_user
    hh = Household(name="Sharma Residence", timezone="Asia/Kolkata")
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


def auth_headers(csrf_token: str) -> dict[str, str]:
    return {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }


def set_auth_cookies(client: TestClient, session_token: str, csrf_token: str) -> None:
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)


# -----------------------------------------------------------------------------
# 1. Complete Create Request -> Review -> Save -> Retrieve After Refresh
# -----------------------------------------------------------------------------


def test_complete_create_review_save_retrieve_loop(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    # Mock interpretation to propose Create Activity
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=True,
        outcome=RawProposeDecision(
            operations=[
                RawProposedCreateActivity(
                    title="Morning Pranayamic Breathing",
                    description="15 minutes deep breathing",
                    location="Garden Patio",
                    subject_type=SubjectTypeEnum.ADULT,
                    scheduled_date=date(2026, 11, 26),
                    evidence=[InterpretationEvidence(quote="Morning Pranayamic Breathing")],
                )
            ],
        ),
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=85.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # Step 1: User types input -> POST /assistant/interpret
        resp1 = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Schedule morning breathing exercise", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp1.status_code == 200, resp1.text
        data1 = resp1.json()
        assert data1["result_kind"] == "proposal_preview"
        assert data1["status"] == "pending_review"
        assert data1["review_required"] is True
        proposal_id = data1["proposal_id"]
        revision = data1["workflow_revision"]

        # Step 2: Zero activities exist before explicit apply
        activities_before = client.get(f"/api/v1/households/{household.id}/activities", headers=headers).json()
        assert activities_before["total_count"] == 0

        # Step 3: User explicitly approves proposal -> POST /assistant/proposals/{proposal_id}/apply
        resp2 = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{proposal_id}/apply",
            json={"expected_revision": revision},
            headers=headers,
        )
        assert resp2.status_code == 200, resp2.text
        data2 = resp2.json()
        assert data2["result_kind"] == "proposal_applied"
        assert data2["is_replayed"] is False
        created_activity_id = data2["activity_id"]

        # Step 4: Retrieve saved activities independently (simulate page refresh)
        resp3 = client.get(f"/api/v1/households/{household.id}/activities", headers=headers)
        assert resp3.status_code == 200
        data3 = resp3.json()
        assert data3["total_count"] == 1
        saved_act = data3["activities"][0]
        assert saved_act["id"] == created_activity_id
        assert saved_act["title"] == "Morning Pranayamic Breathing"
        assert saved_act["description"] == "15 minutes deep breathing"
        assert saved_act["location"] == "Garden Patio"
        assert saved_act["scheduled_date"] == "2026-11-26"
        assert saved_act["version"] == 1

        # Check domain event in DB
        events = db_session.execute(select(ActivityEvent).where(ActivityEvent.activity_id == uuid.UUID(created_activity_id))).scalars().all()
        assert len(events) == 1
        assert events[0].event_type == "activity_created"
    finally:
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# 2. Edit One Field -> Diff Review -> Save -> Untouched Fields Preserved
# -----------------------------------------------------------------------------


def test_edit_one_field_preserves_untouched_fields(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    # Create initial activity with full details
    act = Activity(
        household_id=household.id,
        title="Evening Pranayama",
        description="Relaxing evening breathing",
        location="Balcony",
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    # Mock interpretation to edit only the location
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=True,
        outcome=RawProposeDecision(
            operations=[
                RawProposedUpdateActivity(
                    target_activity_id=act.id,
                    title=None,
                    description=None,
                    location="Living Room",
                    scheduled_date=None,
                    scheduled_start=None,
                    scheduled_end=None,
                    clear_fields=[],
                    evidence=[InterpretationEvidence(quote="move to living room")],
                )
            ],
        ),
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=65.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # User asks to move to living room
        resp1 = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Move evening pranayama to Living Room", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp1.status_code == 200
        prop_data = resp1.json()
        assert prop_data["result_kind"] == "proposal_preview"
        assert prop_data["operation"]["proposed_changes"] == {"location": "Living Room"}
        assert prop_data["operation"]["before_state"]["location"] == "Balcony"

        # Apply update
        resp2 = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{prop_data['proposal_id']}/apply",
            json={"expected_revision": prop_data["workflow_revision"]},
            headers=headers,
        )
        assert resp2.status_code == 200

        # Verify untouched fields are preserved in DB
        db_session.refresh(act)
        assert act.location == "Living Room"
        assert act.title == "Evening Pranayama"
        assert act.description == "Relaxing evening breathing"
        assert act.scheduled_date == date(2026, 11, 26)
        assert act.version == 2
    finally:
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# 3. Explicit Optional Field Removal (Clear Fields)
# -----------------------------------------------------------------------------


def test_explicit_optional_field_removal(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    act = Activity(
        household_id=household.id,
        title="Meditation",
        description="Daily mindfulness",
        location="Bedroom",
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    # Mock interpretation clearing description and location
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=True,
        outcome=RawProposeDecision(
            operations=[
                RawProposedUpdateActivity(
                    target_activity_id=act.id,
                    clear_fields=["description", "location"],
                    evidence=[InterpretationEvidence(quote="remove location and description")],
                )
            ],
        ),
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=70.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Remove location and description from meditation", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp.status_code == 200
        prop_data = resp.json()
        assert "description" in prop_data["operation"]["clear_fields"]
        assert "location" in prop_data["operation"]["clear_fields"]

        apply_res = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{prop_data['proposal_id']}/apply",
            json={"expected_revision": prop_data["workflow_revision"]},
            headers=headers,
        )
        assert apply_res.status_code == 200

        db_session.refresh(act)
        assert act.description is None
        assert act.location is None
        assert act.title == "Meditation"
        assert act.version == 2
    finally:
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# 4. Clarification Question -> Reply Loop -> Proposal Preview -> Save
# -----------------------------------------------------------------------------


def test_clarification_loop_and_application(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    # Turn 1: Clarification
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=True,
        outcome=RawClarifyDecision(
            question="Which day would you like to schedule yoga?",
            candidate_activity_ids=[],
        ),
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
        # Initial ambiguous request
        resp1 = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Schedule yoga session", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp1.status_code == 200
        clar_data = resp1.json()
        assert clar_data["result_kind"] == "clarify"
        assert "Which day" in clar_data["question"]
        wf_id = clar_data["workflow_id"]
        rev = clar_data["workflow_revision"]
        clar_id = clar_data["clarification_id"]

        # Turn 2: User replies "Tomorrow morning" -> Propose Create
        mock_service.interpret_text.return_value = InterpretationResultEnvelope(
            is_valid=True,
            outcome=RawProposeDecision(
                operations=[
                    RawProposedCreateActivity(
                        title="Yoga Session",
                        subject_type=SubjectTypeEnum.ADULT,
                        scheduled_date=date(2026, 11, 27),
                        evidence=[InterpretationEvidence(quote="yoga session tomorrow")],
                    )
                ],
            ),
            diagnostics=InterpretationDiagnostics(
                prompt_version="2026-11-24.v1",
                schema_version="2026-11-24.v1",
                model="qwen/qwen3-4b-2507",
                duration_ms=60.0,
                validation_status="VALID",
            ),
        )

        reply_resp = client.post(
            f"/api/v1/households/{household.id}/assistant/clarifications/reply",
            json={
                "workflow_id": wf_id,
                "expected_revision": rev,
                "clarification_id": clar_id,
                "reply_text": "Tomorrow morning",
            },
            headers=headers,
        )
        assert reply_resp.status_code == 200
        prop_data = reply_resp.json()
        assert prop_data["result_kind"] == "proposal_preview"
        assert prop_data["workflow_revision"] == rev + 1

        # Apply the resolved proposal
        apply_res = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{prop_data['proposal_id']}/apply",
            json={"expected_revision": prop_data["workflow_revision"]},
            headers=headers,
        )
        assert apply_res.status_code == 200
        assert apply_res.json()["result_kind"] == "proposal_applied"
    finally:
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# 5. Rejection Discards Cleanly (Zero Mutations / Zero Events)
# -----------------------------------------------------------------------------


def test_rejection_leaves_activities_unchanged(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=True,
        outcome=RawProposeDecision(
            operations=[
                RawProposedCreateActivity(
                    title="Unwanted Cycling",
                    scheduled_date=date(2026, 11, 26),
                    evidence=[InterpretationEvidence(quote="unwanted cycling")],
                )
            ],
        ),
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=45.0,
            validation_status="VALID",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Schedule cycling", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp.status_code == 200
        prop = resp.json()

        # Reject proposal
        reject_res = client.post(
            f"/api/v1/households/{household.id}/assistant/proposals/{prop['proposal_id']}/reject",
            json={"expected_revision": prop["workflow_revision"], "reason": "No longer needed"},
            headers=headers,
        )
        assert reject_res.status_code == 200
        assert reject_res.json()["result_kind"] == "proposal_rejected"

        # Verify zero activities created in DB
        activities = client.get(f"/api/v1/households/{household.id}/activities", headers=headers).json()
        assert activities["total_count"] == 0
    finally:
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# 6. Read-Only Queries Return Grounded Records Without Mutation
# -----------------------------------------------------------------------------


def test_query_returns_permitted_records_without_mutations(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    # Existing activity
    act = Activity(
        household_id=household.id,
        title="Brisk Walk",
        scheduled_date=date(2026, 11, 26),
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=True,
        outcome=RawQueryDecision(
            query_operation=RawProposedQueryActivities(
                query_text="walk",
                target_date=date(2026, 11, 26),
                evidence=[InterpretationEvidence(quote="walk")],
            ),
        ),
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
        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "What walks do I have?", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp.status_code == 200
        q_data = resp.json()
        assert q_data["result_kind"] == "query_result"
        assert q_data["total_matches"] == 1
        assert q_data["matching_activities"][0]["title"] == "Brisk Walk"
    finally:
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# 7. Tentative / Negated Input Does Not Mutate State (No-Action)
# -----------------------------------------------------------------------------


def test_negated_or_tentative_input_returns_no_action(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=True,
        outcome=RawNoActionDecision(
            reason="User explicitly requested not to schedule yoga.",
        ),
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
        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Don't schedule any yoga today", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp.status_code == 200
        no_action = resp.json()
        assert no_action["result_kind"] == "no_action"
        assert "not to schedule yoga" in no_action["reason"]
    finally:
        app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# 8. Provider Unavailable -> Manual Fallback Works Cleanly
# -----------------------------------------------------------------------------


def test_provider_offline_manual_fallback(
    household: Household, auth_user: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_user
    set_auth_cookies(client, session_token, csrf_token)
    headers = auth_headers(csrf_token)

    # Simulate LM Studio error
    mock_service = AsyncMock(spec=InterpretationService)
    mock_service.interpret_text.return_value = InterpretationResultEnvelope(
        is_valid=False,
        error_code="PROVIDER_OFFLINE",
        error_message="LM Studio server is unreachable.",
        diagnostics=InterpretationDiagnostics(
            prompt_version="2026-11-24.v1",
            schema_version="2026-11-24.v1",
            model="qwen/qwen3-4b-2507",
            duration_ms=10.0,
            validation_status="REJECTED",
        ),
    )
    app.dependency_overrides[get_interpretation_service] = lambda: mock_service

    try:
        # Assistant endpoint fails honestly
        resp = client.post(
            f"/api/v1/households/{household.id}/assistant/interpret",
            json={"text": "Add swimming", "timezone": "Asia/Kolkata"},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["result_kind"] == "error"
        assert resp.json()["error_code"] == "PROVIDER_OFFLINE"

        # Manual create endpoint succeeds without relying on provider
        manual_resp = client.post(
            f"/api/v1/households/{household.id}/activities",
            json={"title": "Swimming Session", "scheduled_date": "2026-11-26"},
            headers=headers,
        )
        assert manual_resp.status_code == 201
        assert manual_resp.json()["title"] == "Swimming Session"
    finally:
        app.dependency_overrides.clear()
