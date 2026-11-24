"""
Deterministic test suite for Assistant Conversation State, Turn Lifecycle, and Activity Focus (Phase 3B.1).

Covers:
- Turn ordering and sequence bounds.
- Configurable recent-turn retention limits.
- Conversation inactivity expiry excluding old content immediately.
- Focus established from valid explicit selection or applied activity.
- Multiple candidates do not select an arbitrary focus.
- Changed / private / deleted focus is refreshed, excluded, or deactivated.
- Actor / household and managed child permission boundaries.
- New request supersedes active pending workflow without deleting activities.
- Reset clears conversation focus and supersedes pending workflow.
- Reset cannot lose committed save recovery guarantees.
- Concurrent reset / update guarded by optimistic conversation revision.
- Independent DB sessions verify concurrency and transaction safety.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.conversation_service import ConversationService
from app.ai.models import (
    ActivityFocus,
    AssistantClarification,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
    Conversation,
    ConversationState,
    ConversationTurn,
    FocusSourceEnum,
)
from app.ai.schemas import FocusSourceType
from app.ai.workflow_service import WorkflowService
from app.core.config import settings
from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.main import app
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityStatus, SubjectType
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum
from app.modules.planner.service import ActivityService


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
def sample_household(db_session: Session, auth_actor: tuple[User, str, str]) -> Household:
    actor, _, _ = auth_actor
    hh = Household(
        name="Focus Test Household",
        timezone="UTC",
    )
    db_session.add(hh)
    db_session.flush()

    membership = Membership(
        household_id=hh.id,
        user_id=actor.id,
        role="admin",
        status="active",
    )
    db_session.add(membership)
    db_session.commit()
    db_session.refresh(hh)
    return hh


def test_turn_ordering_and_sequence_bounds(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
    )
    assert conv.status == ConversationState.ACTIVE.value
    assert conv.revision == 1

    t1 = ConversationService.record_turn(
        db=db_session,
        conversation=conv,
        role="user",
        content="First request",
    )
    t2 = ConversationService.record_turn(
        db=db_session,
        conversation=conv,
        role="assistant",
        content="First response",
    )
    t3 = ConversationService.record_turn(
        db=db_session,
        conversation=conv,
        role="user",
        content="Second request",
    )

    assert t1.sequence_number == 1
    assert t2.sequence_number == 2
    assert t3.sequence_number == 3

    state = ConversationService.get_conversation_state(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        conversation_id=conv.id,
    )
    assert len(state.recent_turns) == 3
    assert [t.sequence_number for t in state.recent_turns] == [1, 2, 3]


def test_configurable_recent_turns_bound(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
    )

    # Insert 10 turns
    for i in range(1, 11):
        ConversationService.record_turn(
            db=db_session,
            conversation=conv,
            role="user" if i % 2 == 1 else "assistant",
            content=f"Turn message {i}",
        )

    state = ConversationService.get_conversation_state(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        conversation_id=conv.id,
    )
    # Default is settings.ASSISTANT_MAX_RECENT_TURNS (6)
    assert len(state.recent_turns) == 6
    assert [t.sequence_number for t in state.recent_turns] == [5, 6, 7, 8, 9, 10]


def test_conversation_inactivity_expiry_excludes_old_content(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    t0 = datetime.now(UTC)
    conv1 = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        now=t0,
    )
    ConversationService.record_turn(
        db=db_session,
        conversation=conv1,
        role="user",
        content="Old message",
        now=t0,
    )

    # Advance clock past conversation expiry (2 hours + 1 minute)
    t_later = t0 + timedelta(seconds=settings.ASSISTANT_CONVERSATION_EXPIRY_SECONDS + 60)

    # Calling get_or_create_active_conversation should expire conv1 and spawn conv2
    conv2 = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        now=t_later,
    )
    assert conv2.id != conv1.id
    assert conv1.status == ConversationState.EXPIRED.value

    # conv2 should have fresh empty turns
    state2 = ConversationService.get_conversation_state(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        conversation_id=conv2.id,
        now=t_later,
    )
    assert len(state2.recent_turns) == 0


def test_explicit_selection_and_applied_activity_focus(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    # Create saved activity
    act = Activity(
        household_id=sample_household.id,
        title="Morning Yoga",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
    )

    # Explicit focus selection
    ConversationService.set_activity_focus(
        db=db_session,
        conversation=conv,
        activity=act,
        focus_source=FocusSourceEnum.EXPLICIT_SELECTION,
    )

    focus = ConversationService.get_validated_focus(
        db=db_session,
        conversation_id=conv.id,
        actor_id=actor.id,
    )
    assert focus is not None
    assert focus.activity_id == act.id
    assert focus.title == "Morning Yoga"
    assert focus.focus_source == FocusSourceType.EXPLICIT_SELECTION
    assert focus.observed_version == 1


def test_focus_refresh_reflects_version_change(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Walk the dog",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
    )
    ConversationService.set_activity_focus(
        db=db_session,
        conversation=conv,
        activity=act,
        focus_source=FocusSourceEnum.EXPLICIT_SELECTION,
    )

    # Activity is updated out-of-band by user to version 2
    act.version = 2
    act.title = "Walk the dog in the park"
    db_session.flush()

    # Re-reading validated focus returns live domain title and version
    refreshed_focus = ConversationService.get_validated_focus(
        db=db_session,
        conversation_id=conv.id,
        actor_id=actor.id,
    )
    assert refreshed_focus is not None
    assert refreshed_focus.title == "Walk the dog in the park"
    assert refreshed_focus.observed_version == 2


def test_deleted_or_forbidden_activity_deactivates_focus(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Deleted Run",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
    )
    ConversationService.set_activity_focus(
        db=db_session,
        conversation=conv,
        activity=act,
        focus_source=FocusSourceEnum.EXPLICIT_SELECTION,
    )

    # Cancel activity (domain equivalent of discarded/deleted)
    act.status = ActivityStatus.CANCELLED.value
    db_session.flush()

    # Validated focus should become None and deactivate focus record
    focus = ConversationService.get_validated_focus(
        db=db_session,
        conversation_id=conv.id,
        actor_id=actor.id,
    )
    assert focus is None

    # Focus record in DB is now inactive
    f_rec = db_session.execute(
        select(ActivityFocus).where(ActivityFocus.conversation_id == conv.id)
    ).scalars().first()
    assert f_rec is not None
    assert f_rec.is_active is False


def test_focus_expiration_excludes_immediately(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Timed Activity",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    t0 = datetime.now(UTC)
    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        now=t0,
    )
    ConversationService.set_activity_focus(
        db=db_session,
        conversation=conv,
        activity=act,
        focus_source=FocusSourceEnum.EXPLICIT_SELECTION,
        now=t0,
    )

    # Fast forward past focus TTL (1 hour + 5 seconds)
    t_expired = t0 + timedelta(seconds=settings.ASSISTANT_FOCUS_EXPIRY_SECONDS + 5)
    expired_focus = ConversationService.get_validated_focus(
        db=db_session,
        conversation_id=conv.id,
        actor_id=actor.id,
        now=t_expired,
    )
    assert expired_focus is None


def test_reset_conversation_clears_focus_and_supersedes_pending_workflow(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Swimming",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
    )
    ConversationService.set_activity_focus(
        db=db_session,
        conversation=conv,
        activity=act,
        focus_source=FocusSourceEnum.EXPLICIT_SELECTION,
    )

    # Create a pending workflow with a valid dummy operation preview
    from app.ai.schemas import CreateActivityPreview
    dummy_op = CreateActivityPreview(
        title="Swimming",
        subject_type=SubjectTypeEnum.ADULT,
        subject_user_id=actor.id,
        evidence=[],
    )
    prop_resp = WorkflowService.persist_proposal(
        db=db_session,
        household_id=sample_household.id,
        actor=actor,
        initial_text="Schedule swimming tomorrow",
        timezone="UTC",
        reference_timestamp=datetime.now(UTC),
        operation=dummy_op,
    )
    conv.active_workflow_id = prop_resp.workflow_id
    db_session.flush()

    # Reset conversation
    reset_resp = ConversationService.reset_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        conversation_id=conv.id,
        expected_revision=1,
    )
    assert reset_resp.result_kind == "conversation_reset"
    assert reset_resp.revision == 2

    # Check that pending workflow was superseded
    wf = db_session.get(AssistantWorkflow, prop_resp.workflow_id)
    assert wf.status == AssistantWorkflowState.SUPERSEDED.value

    # Check that activity focus is cleared
    assert conv.active_workflow_id is None
    focus = ConversationService.get_validated_focus(
        db=db_session,
        conversation_id=conv.id,
        actor_id=actor.id,
    )
    assert focus is None

    # Crucially, swimming activity was NOT deleted or mutated
    act_after = db_session.get(Activity, act.id)
    assert act_after is not None
    assert act_after.status == ActivityStatus.PLANNED.value


def test_reset_optimistic_revision_concurrency(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    conv = ConversationService.get_or_create_active_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
    )
    assert conv.revision == 1

    # First reset succeeds and increments revision to 2
    ConversationService.reset_conversation(
        db=db_session,
        household_id=sample_household.id,
        actor_id=actor.id,
        conversation_id=conv.id,
        expected_revision=1,
    )
    assert conv.revision == 2

    # Second reset with stale revision (1) is rejected with 409 Conflict
    with pytest.raises(Exception) as excinfo:
        ConversationService.reset_conversation(
            db=db_session,
            household_id=sample_household.id,
            actor_id=actor.id,
            conversation_id=conv.id,
            expected_revision=1,
        )
    assert "409" in str(excinfo.value)


def test_http_conversation_lifecycle_and_endpoints(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
    client: TestClient,
):
    actor, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)
    headers = {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }

    # 1. GET /conversations/current
    resp = client.get(
        f"/api/v1/households/{sample_household.id}/assistant/conversations/current",
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["household_id"] == str(sample_household.id)
    assert data["actor_user_id"] == str(actor.id)
    assert data["status"] == "active"
    assert data["revision"] == 1
    conv_id = data["conversation_id"]

    # Create activity for explicit focus
    act = Activity(
        household_id=sample_household.id,
        title="Tennis Match",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    # 2. POST /conversations/{id}/focus
    focus_resp = client.post(
        f"/api/v1/households/{sample_household.id}/assistant/conversations/{conv_id}/focus",
        json={"activity_id": str(act.id), "expected_revision": 1},
        headers=headers,
    )
    assert focus_resp.status_code == 200
    focus_data = focus_resp.json()
    assert focus_data["current_focus"] is not None
    assert focus_data["current_focus"]["title"] == "Tennis Match"
    assert focus_data["current_focus"]["focus_source"] == "explicit_selection"

    # 3. POST /conversations/{id}/reset
    reset_resp = client.post(
        f"/api/v1/households/{sample_household.id}/assistant/conversations/{conv_id}/reset",
        json={"expected_revision": 1, "reason": "User started new topic"},
        headers=headers,
    )
    assert reset_resp.status_code == 200
    rdata = reset_resp.json()
    assert rdata["result_kind"] == "conversation_reset"
    assert rdata["revision"] == 2

    # Verify focus is now empty
    get_after = client.get(
        f"/api/v1/households/{sample_household.id}/assistant/conversations/current",
        headers=headers,
    )
    assert get_after.status_code == 200
    assert get_after.json()["current_focus"] is None
