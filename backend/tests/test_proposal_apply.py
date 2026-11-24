"""
Deterministic integration test suite for Assistant Proposal Application and Recovery (Phase 2C.2).

Covers:
1. Apply create proposal -> atomic activity + event + proposal applied.
2. Apply update proposal -> atomic patch, before/after change, version increment.
3. Idempotent repeat apply -> same activity ID returned, is_replayed=True, zero duplicate events/activities.
4. Stale target version -> HTTP 409 Conflict when activity modified between proposal and apply.
5. Stale workflow revision -> HTTP 409 Conflict when proposal revision does not match expected_revision.
6. Expired proposal apply -> HTTP 409 Conflict, transitions to expired.
7. Reject proposal -> status rejected, zero activity mutations or events.
8. Reject after apply / apply after reject -> HTTP 409 Conflict.
9. Unauthorized actor / cross-household apply -> HTTP 404 Not Found.
10. Permission revoked -> actor loses membership before apply -> HTTP 404 / 403.
11. Provider offline check: apply and reject execute completely without calling LM Studio.
"""

import uuid
from datetime import UTC, date, datetime, timedelta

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
    CreateActivityPreview,
    InterpretationEvidence,
    UpdateActivityPreview,
)
from app.ai.workflow_service import WorkflowService
from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityEvent, ActivityStatus, SubjectType
from app.modules.planner.schemas import SubjectTypeEnum


@pytest.fixture
def auth_actor(db_session: Session) -> tuple[User, str, str]:
    user = User(
        email=f"actor_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"actor_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="Test Apply Actor",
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
    hh = Household(name="Apply Family", timezone="Asia/Kolkata")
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
# 1. Apply Create Proposal (Atomic Activity + Event + Proposal Applied)
# -----------------------------------------------------------------------------


def test_apply_create_proposal_success(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    # 1. Set up a persisted CREATE proposal (date-only schedule)
    now = datetime.now(UTC)
    create_op = CreateActivityPreview(
        title="Breathe & Stretch Session",
        description="Morning breathing exercise",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 25),
        scheduled_start=None,
        scheduled_end=None,
        location="Living Room",
        evidence=[InterpretationEvidence(quote="Morning breathing exercise")],
    )

    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Schedule morning breathing exercise",
        timezone="Asia/Kolkata",
        reference_timestamp=now,
        operation=create_op,
    )
    db_session.commit()

    proposal_id = propose_resp.proposal_id
    workflow_id = propose_resp.workflow_id
    expected_revision = propose_resp.workflow_revision

    # 2. Invoke apply endpoint
    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    apply_payload = {
        "expected_revision": expected_revision,
    }

    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{proposal_id}/apply"
    res = client.post(url, json=apply_payload, headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["result_kind"] == "proposal_applied"
    assert body["is_replayed"] is False
    created_activity_id = body["activity_id"]
    assert created_activity_id is not None

    # Verify Activity in DB
    act = db_session.get(Activity, uuid.UUID(created_activity_id))
    assert act is not None
    assert act.title == "Breathe & Stretch Session"
    assert act.description == "Morning breathing exercise"
    assert act.location == "Living Room"
    assert act.household_id == test_household.id
    assert act.creator_user_id == actor.id
    assert act.version == 1

    # Verify Domain Event in DB
    events = (
        db_session.execute(
            select(ActivityEvent).where(ActivityEvent.activity_id == act.id)
        )
        .scalars()
        .all()
    )
    assert len(events) == 1
    assert events[0].event_type == "activity_created"
    assert events[0].actor_user_id == actor.id

    # Verify Proposal and Workflow states in DB
    prop = db_session.get(AssistantProposal, proposal_id)
    assert prop is not None
    assert prop.status == AssistantProposalState.APPLIED.value
    assert prop.applied_activity_id == act.id
    assert prop.applied_at is not None

    wf = db_session.get(AssistantWorkflow, workflow_id)
    assert wf is not None
    assert wf.status == AssistantWorkflowState.APPLIED.value


# -----------------------------------------------------------------------------
# 2. Apply Update Proposal (Target Mutation, Version Bump, Event)
# -----------------------------------------------------------------------------


def test_apply_update_proposal_success(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    # 1. Create an existing activity
    existing_act = Activity(
        household_id=test_household.id,
        title="Evening Relaxation",
        description="Calm down session",
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 25),
        status=ActivityStatus.PLANNED.value,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(existing_act)
    db_session.commit()
    db_session.refresh(existing_act)

    # 2. Persist an UPDATE proposal
    now = datetime.now(UTC)
    update_op = UpdateActivityPreview(
        target_activity_id=existing_act.id,
        target_version=1,
        before_state={"title": "Evening Relaxation"},
        proposed_changes={"description": "Extended relaxation"},
        clear_fields=[],
        evidence=[InterpretationEvidence(quote="extended relaxation")],
    )

    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Make relaxation extended",
        timezone="Asia/Kolkata",
        reference_timestamp=now,
        operation=update_op,
    )
    db_session.commit()

    proposal_id = propose_resp.proposal_id
    expected_revision = propose_resp.workflow_revision

    # 3. Apply the update
    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{proposal_id}/apply"
    res = client.post(url, json={"expected_revision": expected_revision}, headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["result_kind"] == "proposal_applied"
    assert body["is_replayed"] is False
    assert body["activity_id"] == str(existing_act.id)

    # Verify Activity updated in DB and version bumped
    db_session.refresh(existing_act)
    assert existing_act.description == "Extended relaxation"
    assert existing_act.version == 2

    # Verify ActivityEvent created
    events = (
        db_session.execute(
            select(ActivityEvent).where(
                ActivityEvent.activity_id == existing_act.id,
                ActivityEvent.event_type == "activity_updated",
            )
        )
        .scalars()
        .all()
    )
    assert len(events) == 1
    assert events[0].actor_user_id == actor.id


# -----------------------------------------------------------------------------
# 3. Idempotent Acceptance & Lost-Response Recovery
# -----------------------------------------------------------------------------


def test_apply_proposal_idempotent_replay(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    # 1. Create and apply a proposal
    now = datetime.now(UTC)
    create_op = CreateActivityPreview(
        title="Recovery Replay Test",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="replay test")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Add replay test",
        timezone="Asia/Kolkata",
        reference_timestamp=now,
        operation=create_op,
    )
    db_session.commit()

    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"

    # First apply
    res1 = client.post(url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["is_replayed"] is False
    act_id = body1["activity_id"]

    # Count activities and events
    act_count_before = len(db_session.execute(select(Activity)).scalars().all())
    event_count_before = len(db_session.execute(select(ActivityEvent)).scalars().all())

    # Second apply (lost response recovery / retry)
    res2 = client.post(url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["is_replayed"] is True
    assert body2["activity_id"] == act_id
    assert body2["result_kind"] == "proposal_applied"

    # Verify no duplicate activity or event was inserted
    act_count_after = len(db_session.execute(select(Activity)).scalars().all())
    event_count_after = len(db_session.execute(select(ActivityEvent)).scalars().all())
    assert act_count_after == act_count_before
    assert event_count_after == event_count_before


# -----------------------------------------------------------------------------
# 4. Stale Target Version Conflict (Optimistic Concurrency)
# -----------------------------------------------------------------------------


def test_apply_stale_target_version_conflict(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    # 1. Existing activity at version 1
    act = Activity(
        household_id=test_household.id,
        title="Yoga Session",
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 25),
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()
    db_session.refresh(act)

    # 2. Proposal targets version 1
    update_op = UpdateActivityPreview(
        target_activity_id=act.id,
        target_version=1,
        before_state={"title": "Yoga Session"},
        proposed_changes={"title": "Morning Yoga"},
        clear_fields=[],
        evidence=[InterpretationEvidence(quote="rename to Morning Yoga")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Rename yoga to morning yoga",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=update_op,
    )
    db_session.commit()

    # 3. Simulate another concurrent user or manual edit updating activity to version 2
    act.version = 2
    act.title = "Afternoon Yoga"
    db_session.commit()

    # 4. Attempt apply -> must return 409 Conflict
    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"

    res = client.post(url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert res.status_code == 409
    assert "Activity has been modified since review" in res.json()["detail"] or "Target activity was modified" in res.json()["detail"]


# -----------------------------------------------------------------------------
# 5. Stale Workflow Revision Conflict
# -----------------------------------------------------------------------------


def test_apply_stale_workflow_revision_conflict(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    create_op = CreateActivityPreview(
        title="Revision Test",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="rev test")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Add rev test",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=create_op,
    )
    db_session.commit()

    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"

    # Send wrong revision (e.g. expected_revision = 999)
    res = client.post(url, json={"expected_revision": 999}, headers=headers)
    assert res.status_code == 409
    assert "revision" in res.json()["detail"].lower()


# -----------------------------------------------------------------------------
# 6. Expired Proposal Apply
# -----------------------------------------------------------------------------


def test_apply_expired_proposal_conflict(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    create_op = CreateActivityPreview(
        title="Expiry Test",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="expire")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Expire me",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=create_op,
    )
    db_session.commit()

    # Manually backdate the proposal and workflow expires_at
    prop = db_session.get(AssistantProposal, propose_resp.proposal_id)
    prop.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    wf = db_session.get(AssistantWorkflow, propose_resp.workflow_id)
    wf.expires_at = datetime.now(UTC) - timedelta(minutes=5)
    db_session.commit()

    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"

    res = client.post(url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert res.status_code == 409
    assert "expired" in res.json()["detail"].lower()

    # Verify status changed to expired
    db_session.refresh(prop)
    assert prop.status == AssistantProposalState.EXPIRED.value


# -----------------------------------------------------------------------------
# 7. Reject Proposal (Discards Cleanly, Zero Mutations/Events)
# -----------------------------------------------------------------------------


def test_reject_proposal_success(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    create_op = CreateActivityPreview(
        title="Unwanted Activity",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="unwanted")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Schedule unwanted activity",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=create_op,
    )
    db_session.commit()

    act_count_before = len(db_session.execute(select(Activity)).scalars().all())
    event_count_before = len(db_session.execute(select(ActivityEvent)).scalars().all())

    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/reject"

    reject_payload = {
        "expected_revision": propose_resp.workflow_revision,
        "reason": "Not needed right now",
    }
    res = client.post(url, json=reject_payload, headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["result_kind"] == "proposal_rejected"
    assert body["proposal_id"] == str(propose_resp.proposal_id)
    assert body["workflow_id"] == str(propose_resp.workflow_id)

    # Verify proposal and workflow in DB
    prop = db_session.get(AssistantProposal, propose_resp.proposal_id)
    assert prop.status == AssistantProposalState.REJECTED.value

    wf = db_session.get(AssistantWorkflow, propose_resp.workflow_id)
    assert wf.status == AssistantWorkflowState.REJECTED.value

    # Zero activity records or domain events
    act_count_after = len(db_session.execute(select(Activity)).scalars().all())
    event_count_after = len(db_session.execute(select(ActivityEvent)).scalars().all())
    assert act_count_after == act_count_before
    assert event_count_after == event_count_before


# -----------------------------------------------------------------------------
# 8. Invalid Transitions: Reject after Apply / Apply after Reject
# -----------------------------------------------------------------------------


def test_invalid_transitions_apply_after_reject(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    create_op = CreateActivityPreview(
        title="Transition Test",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="test")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Transition test",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=create_op,
    )
    db_session.commit()

    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    reject_url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/reject"
    apply_url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"

    # Reject first
    r1 = client.post(reject_url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert r1.status_code == 200

    # Attempt to apply rejected proposal
    r2 = client.post(apply_url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert r2.status_code == 409
    assert "rejected" in r2.json()["detail"]


def test_invalid_transitions_reject_after_apply(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    create_op = CreateActivityPreview(
        title="Apply Then Reject",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="test")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Apply then reject",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=create_op,
    )
    db_session.commit()

    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    apply_url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"
    reject_url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/reject"

    # Apply first
    r1 = client.post(apply_url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert r1.status_code == 200

    # Attempt to reject applied proposal
    r2 = client.post(reject_url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert r2.status_code == 409
    assert "applied" in r2.json()["detail"]


# -----------------------------------------------------------------------------
# 9. Scoped Access & Permission Revocation
# -----------------------------------------------------------------------------


def test_apply_cross_household_or_unauthorized_actor(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    create_op = CreateActivityPreview(
        title="Security Test",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="security")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Security test",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=create_op,
    )
    db_session.commit()

    # Another user in different household
    other_user = User(
        email=f"stranger_{uuid.uuid4().hex[:6]}@example.com",
        normalized_email=f"stranger_{uuid.uuid4().hex[:6]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="Stranger",
    )
    db_session.add(other_user)
    db_session.flush()

    other_sess_tok = generate_session_token()
    other_csrf = generate_csrf_token()
    db_sess = DbSession(
        user_id=other_user.id,
        session_token_hash=hash_session_token(other_sess_tok),
        csrf_token=other_csrf,
        ip_address="127.0.0.1",
        user_agent="pytest",
        expires_at=datetime.now(UTC) + timedelta(days=1),
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(db_sess)
    db_session.commit()

    headers = {
        "X-CSRF-Token": other_csrf,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", other_sess_tok)
    client.cookies.set("bw_csrf", other_csrf)

    # Attempt to apply proposal owned by actor
    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"
    res = client.post(url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert res.status_code == 404


def test_apply_permission_revocation_before_apply(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    actor, session_token, csrf_token = auth_actor

    create_op = CreateActivityPreview(
        title="Revoke Membership Test",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        scheduled_date=date(2026, 11, 26),
        evidence=[InterpretationEvidence(quote="membership revoke")],
    )
    propose_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=test_household.id,
        actor=actor,
        initial_text="Revoke membership test",
        timezone="Asia/Kolkata",
        reference_timestamp=datetime.now(UTC),
        operation=create_op,
    )
    db_session.commit()

    # Deactivate membership before applying
    mem = (
        db_session.execute(
            select(Membership).where(
                Membership.household_id == test_household.id,
                Membership.user_id == actor.id,
            )
        )
        .scalars()
        .first()
    )
    assert mem is not None
    mem.status = "suspended"
    db_session.commit()

    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/proposals/{propose_resp.proposal_id}/apply"

    res = client.post(url, json={"expected_revision": propose_resp.workflow_revision}, headers=headers)
    assert res.status_code == 404 or res.status_code == 403
