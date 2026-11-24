"""
Concise, isolated test suite for Phase 3D.1:
Retention enforcement and safe cleanup foundation.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.candidate_retrieval import CandidateRetrievalService
from app.ai.models import (
    ActivityFocus,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
    Conversation,
    ConversationTurn,
)
from app.ai.schemas import ProposalApplyResponse
from app.ai.workflow_service import WorkflowService
from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.modules.households.models import ChildProfile, GuardianRelationship, Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import (
    Activity,
    ActivityEvent,
    ActivityIdempotency,
    ActivityProgressReport,
    ActivityStatus,
    ProgressKind,
    ProgressStatus,
    ProgressUnit,
    SubjectType,
    utc_now,
)
from app.modules.planner.progress_service import ProgressService
from app.modules.planner.retention_service import RetentionCleanupService
from app.modules.planner.schemas import (
    ActivityCompleteRequest,
    ActivityListQuery,
    ActivityReopenRequest,
    ActivityStatusEnum,
    ManualCreateActivityRequest,
    SubjectTypeEnum,
)
from app.modules.planner.service import ActivityService


@pytest.fixture
def test_setup(db_session: Session) -> dict:
    user = User(
        email=f"retention_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"retention_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="Retention Actor",
    )
    db_session.add(user)
    db_session.flush()

    household = Household(
        name=f"Retention Household {uuid.uuid4().hex[:6]}",
        timezone="UTC",
    )
    db_session.add(household)
    db_session.flush()

    membership = Membership(
        user_id=user.id,
        household_id=household.id,
        role="owner",
    )
    db_session.add(membership)

    child = ChildProfile(
        household_id=household.id,
        display_name="Leo",
        age_group="child",
        status="active",
        version=1,
    )
    db_session.add(child)
    db_session.flush()

    guardian_rel = GuardianRelationship(
        child_id=child.id,
        user_id=user.id,
        status="active",
    )
    db_session.add(guardian_rel)
    db_session.commit()

    return {
        "user": user,
        "household": household,
        "child": child,
    }


def test_active_old_activity_preserved(db_session: Session, test_setup: dict):
    """Active activity created long ago is preserved and never purge-eligible."""
    now = utc_now()
    old_time = now - timedelta(days=100)

    act = Activity(
        household_id=test_setup["household"].id,
        creator_user_id=test_setup["user"].id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=test_setup["child"].id,
        title="Old Active Breathing Exercise",
        status=ActivityStatus.IN_PROGRESS.value,
        scheduled_date=old_time.date(),
        created_at=old_time,
        updated_at=old_time,
        completed_at=None,
        purge_eligible_at=None,
    )
    db_session.add(act)
    db_session.commit()

    stats = RetentionCleanupService.inspect_purge_eligibility(
        db=db_session,
        household_id=test_setup["household"].id,
    )
    assert stats.purged_activities_count == 0

    purge_stats = RetentionCleanupService.purge_eligible_activities(
        db=db_session,
        household_id=test_setup["household"].id,
    )
    assert purge_stats.purged_activities_count == 0

    refreshed = db_session.get(Activity, act.id)
    assert refreshed is not None
    assert refreshed.status == ActivityStatus.IN_PROGRESS.value


def test_completed_activity_archive_and_immediate_expiry(db_session: Session, test_setup: dict):
    """Completed unexpired visible in archive; expired (purge_eligible_at <= now) excluded from all."""
    now = utc_now()
    # 1. Unexpired completed activity
    unexp_comp = now - timedelta(days=5)
    act_unexp = Activity(
        household_id=test_setup["household"].id,
        creator_user_id=test_setup["user"].id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=test_setup["child"].id,
        title="Recent Completed Activity",
        status=ActivityStatus.COMPLETED.value,
        scheduled_date=unexp_comp.date(),
        created_at=unexp_comp,
        updated_at=unexp_comp,
        completed_at=unexp_comp,
        purge_eligible_at=unexp_comp + timedelta(days=30),
    )
    # 2. Expired completed activity
    exp_comp = now - timedelta(days=31)
    act_exp = Activity(
        household_id=test_setup["household"].id,
        creator_user_id=test_setup["user"].id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=test_setup["child"].id,
        title="Expired Completed Activity",
        status=ActivityStatus.COMPLETED.value,
        scheduled_date=exp_comp.date(),
        created_at=exp_comp,
        updated_at=exp_comp,
        completed_at=exp_comp,
        purge_eligible_at=exp_comp + timedelta(days=30),
    )
    db_session.add_all([act_unexp, act_exp])
    db_session.commit()

    # Default list excludes both completed
    default_list, _ = ActivityService.list_activities(
        db=db_session,
        household_id=test_setup["household"].id,
        actor_id=test_setup["user"].id,
        query=ActivityListQuery(),
    )
    assert not any(a.id in (act_unexp.id, act_exp.id) for a in default_list)

    # Archive query includes unexpired, excludes expired
    archive_list, _ = ActivityService.list_activities(
        db=db_session,
        household_id=test_setup["household"].id,
        actor_id=test_setup["user"].id,
        query=ActivityListQuery(include_archived=True),
    )
    assert any(a.id == act_unexp.id for a in archive_list)
    assert not any(a.id == act_exp.id for a in archive_list)

    # get_activity raises 404 for expired
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        ActivityService.get_activity(
            db=db_session,
            household_id=test_setup["household"].id,
            actor_id=test_setup["user"].id,
            activity_id=act_exp.id,
        )
    assert exc.value.status_code == 404

    # Candidate retrieval excludes expired
    candidate_res = CandidateRetrievalService.retrieve_permitted_candidates(
        db=db_session,
        household_id=test_setup["household"].id,
        actor_id=test_setup["user"].id,
        user_text="Expired Completed Activity",
        request_date=now.date(),
    )
    assert not any(c.id == act_exp.id for c in candidate_res.candidates)


def test_reopen_and_repeated_complete_lifecycle(db_session: Session, test_setup: dict):
    """Reopen clears purge_eligible_at; reopen at/after deadline fails 409; repeat complete preserves purge deadline."""
    now = utc_now()
    comp_time = now - timedelta(days=10)
    purge_time = comp_time + timedelta(days=30)

    act = Activity(
        household_id=test_setup["household"].id,
        creator_user_id=test_setup["user"].id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=test_setup["child"].id,
        title="Reopenable Activity",
        status=ActivityStatus.COMPLETED.value,
        scheduled_date=comp_time.date(),
        created_at=comp_time,
        updated_at=comp_time,
        completed_at=comp_time,
        purge_eligible_at=purge_time,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    # Repeated complete preserves purge_eligible_at (replay returns existing activity without bumping version)
    c_repeat = ProgressService.complete_activity(
        db=db_session,
        household_id=test_setup["household"].id,
        activity_id=act.id,
        actor=test_setup["user"],
        req=ActivityCompleteRequest(expected_version=1),
        now=now,
    )
    from app.ai.workflow_service import ensure_utc
    assert ensure_utc(c_repeat.purge_eligible_at) == ensure_utc(purge_time)
    assert c_repeat.version == 1

    # Reopen before deadline succeeds and clears purge_eligible_at
    reopened = ProgressService.reopen_activity(
        db=db_session,
        household_id=test_setup["household"].id,
        activity_id=act.id,
        actor=test_setup["user"],
        req=ActivityReopenRequest(expected_version=1),
        now=now,
    )
    assert reopened.completed_at is None
    assert reopened.purge_eligible_at is None

    # Now simulate an expired completed activity for reopen attempt
    act_expired = Activity(
        household_id=test_setup["household"].id,
        creator_user_id=test_setup["user"].id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=test_setup["child"].id,
        title="Expired Reopen Attempt",
        status=ActivityStatus.COMPLETED.value,
        scheduled_date=comp_time.date(),
        created_at=comp_time,
        updated_at=comp_time,
        completed_at=now - timedelta(days=32),
        purge_eligible_at=now - timedelta(days=2),
        version=1,
    )
    db_session.add(act_expired)
    db_session.commit()

    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        ProgressService.reopen_activity(
            db=db_session,
            household_id=test_setup["household"].id,
            activity_id=act_expired.id,
            actor=test_setup["user"],
            req=ActivityReopenRequest(expected_version=1),
            now=now,
        )
    assert exc_info.value.status_code == 409
    assert "retention" in exc_info.value.detail.lower()


def test_purge_execution_and_tombstone_replays(db_session: Session, test_setup: dict):
    """Purge execution deletes activity and derived context; proposal and idempotency replays return safe tombstones."""
    now = utc_now()
    comp_time = now - timedelta(days=35)
    purge_time = comp_time + timedelta(days=30)

    act = Activity(
        household_id=test_setup["household"].id,
        creator_user_id=test_setup["user"].id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=test_setup["child"].id,
        title="Purgeable Session",
        status=ActivityStatus.COMPLETED.value,
        scheduled_date=comp_time.date(),
        created_at=comp_time,
        updated_at=comp_time,
        completed_at=comp_time,
        purge_eligible_at=purge_time,
    )
    db_session.add(act)
    db_session.flush()

    # Progress report
    report = ActivityProgressReport(
        activity_id=act.id,
        household_id=test_setup["household"].id,
        actor_user_id=test_setup["user"].id,
        progress_kind=ProgressKind.DURATION.value,
        amount=20.0,
        unit=ProgressUnit.MINUTES.value,
        status=ProgressStatus.ACTIVE.value,
        occurrence_time=comp_time,
    )
    db_session.add(report)

    # Event
    event = ActivityEvent(
        activity_id=act.id,
        household_id=test_setup["household"].id,
        actor_user_id=test_setup["user"].id,
        event_type="completed",
        payload=json.dumps({"note": "Session done", "title": act.title}),
    )
    db_session.add(event)

    # Focus & Conversation
    conversation = Conversation(
        household_id=test_setup["household"].id,
        actor_user_id=test_setup["user"].id,
        expires_at=now + timedelta(days=1),
    )
    db_session.add(conversation)
    db_session.flush()

    focus = ActivityFocus(
        conversation_id=conversation.id,
        activity_id=act.id,
        focus_source="explicit_mention",
        is_active=True,
        expires_at=now + timedelta(days=1),
    )
    db_session.add(focus)

    # Proposal
    workflow = AssistantWorkflow(
        household_id=test_setup["household"].id,
        actor_user_id=test_setup["user"].id,
        status=AssistantWorkflowState.APPLIED.value,
        revision=1,
        initial_text="Update session",
        timezone="UTC",
        reference_timestamp=now,
        expires_at=now + timedelta(days=1),
    )
    db_session.add(workflow)
    db_session.flush()

    proposal = AssistantProposal(
        workflow_id=workflow.id,
        household_id=test_setup["household"].id,
        actor_user_id=test_setup["user"].id,
        operation="update",
        target_activity_id=act.id,
        applied_activity_id=act.id,
        proposed_changes={"title": "Purgeable Session Updated"},
        before_state={"title": act.title, "status": "in_progress"},
        status=AssistantProposalState.APPLIED.value,
        expires_at=now + timedelta(days=1),
    )
    db_session.add(proposal)

    # Idempotency
    idemp_key = f"key_{uuid.uuid4().hex[:10]}"
    req_dict = {
        "title": "Purgeable Session",
        "description": None,
        "location": None,
        "subject_type": "child",
        "subject_child_id": str(test_setup["child"].id),
        "scheduled_date": comp_time.date().isoformat(),
        "scheduled_start": None,
        "scheduled_end": None,
    }
    payload_hash = hashlib.sha256(json.dumps(req_dict, sort_keys=True).encode("utf-8")).hexdigest()
    idemp = ActivityIdempotency(
        household_id=test_setup["household"].id,
        actor_user_id=test_setup["user"].id,
        operation="create_activity",
        idempotency_key=idemp_key,
        payload_hash=payload_hash,
        activity_id=act.id,
    )
    db_session.add(idemp)
    db_session.commit()

    act_id = act.id
    report_id = report.id
    event_id = event.id
    focus_id = focus.id
    prop_id = proposal.id

    # Execute purge
    purge_stats = RetentionCleanupService.purge_eligible_activities(
        db=db_session,
        household_id=test_setup["household"].id,
    )
    assert purge_stats.purged_activities_count >= 1
    assert len(purge_stats.errors) == 0

    # Activity & derived items deleted (use fresh queries)
    assert db_session.execute(select(Activity).where(Activity.id == act_id)).scalar_one_or_none() is None
    assert db_session.execute(select(ActivityProgressReport).where(ActivityProgressReport.id == report_id)).scalar_one_or_none() is None
    assert db_session.execute(select(ActivityEvent).where(ActivityEvent.id == event_id)).scalar_one_or_none() is None
    assert db_session.execute(select(ActivityFocus).where(ActivityFocus.id == focus_id)).scalar_one_or_none() is None

    # Proposal sanitized with tombstone
    refreshed_p = db_session.execute(select(AssistantProposal).where(AssistantProposal.id == prop_id)).scalar_one_or_none()
    assert refreshed_p is not None
    assert refreshed_p.target_activity_id is None
    assert refreshed_p.applied_activity_id is None
    assert refreshed_p.proposed_changes.get("purged") is True

    # Proposal replay returns safe is_purged tombstone
    res: ProposalApplyResponse = WorkflowService.apply_proposal(
        db=db_session,
        household_id=test_setup["household"].id,
        proposal_id=prop_id,
        actor=test_setup["user"],
        expected_revision=1,
    )
    assert res.is_purged is True
    assert res.activity_id is None

    # Idempotent creation replay returns 410 GONE
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_410:
        ActivityService.create_activity(
            db=db_session,
            household_id=test_setup["household"].id,
            actor=test_setup["user"],
            req=ManualCreateActivityRequest(
                title="Purgeable Session",
                subject_type=SubjectTypeEnum.CHILD,
                subject_child_id=test_setup["child"].id,
                scheduled_date=comp_time.date(),
            ),
            idempotency_key=idemp_key,
        )
    assert exc_410.value.status_code == 410
    assert "retention policy" in exc_410.value.detail.lower()
