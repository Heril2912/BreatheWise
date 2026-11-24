"""
Focused verification tests for Phase 3D.2:
- Scenario A: Complete activity -> retrieve in archive -> reopen before expiry -> active with progress preserved.
- Scenario B: Controlled clock purge execution removes expired completed items & derived context, active remains, replay of old applied proposal returns tombstone and cannot recreate record.
- Scenario C: Scheduled cleanup worker starts, executes bounded cleanup callback, and stops cleanly.
"""

import asyncio
import hashlib
import json
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.models import (
    ActivityFocus,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
    Conversation,
)
from app.ai.schemas import ProposalApplyResponse
from app.ai.workflow_service import WorkflowService
from app.core.security import hash_password
from app.modules.households.models import ChildProfile, GuardianRelationship, Household, Membership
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
from app.modules.planner.retention_worker import run_cleanup_iteration, start_retention_worker, stop_retention_worker
from app.modules.planner.schemas import (
    ActivityCompleteRequest,
    ActivityListQuery,
    ActivityReopenRequest,
    ManualCreateActivityRequest,
    SubjectTypeEnum,
)
from app.modules.planner.service import ActivityService


@pytest.fixture
def phase3d2_setup(db_session: Session) -> dict:
    user = User(
        email=f"p3d2_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"p3d2_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="Phase3D2 Tester",
    )
    db_session.add(user)
    db_session.flush()

    household = Household(
        name=f"Phase3D2 Household {uuid.uuid4().hex[:6]}",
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
        display_name="Maya",
        age_group="child",
        status="active",
        version=1,
    )
    db_session.add(child)
    db_session.flush()

    rel = GuardianRelationship(
        child_id=child.id,
        user_id=user.id,
        status="active",
    )
    db_session.add(rel)
    db_session.commit()

    return {
        "user": user,
        "household": household,
        "child": child,
    }


def test_scenario_a_complete_archive_reopen_lifecycle(db_session: Session, phase3d2_setup: dict):
    """
    Check A: Lifecycle integration scenario:
    Complete an activity -> retrieve it in archive -> reopen before expiry ->
    retrieve it as active with progress history preserved.
    """
    now = utc_now()
    user = phase3d2_setup["user"]
    hh = phase3d2_setup["household"]
    child = phase3d2_setup["child"]

    # 1. Create active activity with progress
    act = Activity(
        household_id=hh.id,
        creator_user_id=user.id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=child.id,
        title="Morning Inhaler & Breathing",
        status=ActivityStatus.IN_PROGRESS.value,
        scheduled_date=now.date(),
        version=1,
    )
    db_session.add(act)
    db_session.flush()

    report = ActivityProgressReport(
        activity_id=act.id,
        household_id=hh.id,
        actor_user_id=user.id,
        progress_kind=ProgressKind.DURATION.value,
        amount=15.0,
        unit=ProgressUnit.MINUTES.value,
        status=ProgressStatus.ACTIVE.value,
        occurrence_time=now,
    )
    db_session.add(report)
    db_session.commit()

    # 2. Complete the activity
    completed = ProgressService.complete_activity(
        db=db_session,
        household_id=hh.id,
        activity_id=act.id,
        actor=user,
        req=ActivityCompleteRequest(expected_version=1),
        now=now,
    )
    db_session.commit()
    assert completed.status == ActivityStatus.COMPLETED.value
    assert completed.completed_at is not None
    assert completed.purge_eligible_at is not None

    # 3. Active listing excludes it
    active_list, _ = ActivityService.list_activities(
        db=db_session,
        household_id=hh.id,
        actor_id=user.id,
        query=ActivityListQuery(),
    )
    assert not any(a.id == act.id for a in active_list)

    # 4. Archive listing retrieves it
    archive_list, _ = ActivityService.list_activities(
        db=db_session,
        household_id=hh.id,
        actor_id=user.id,
        query=ActivityListQuery(include_archived=True),
    )
    found_archived = [a for a in archive_list if a.id == act.id]
    assert len(found_archived) == 1
    assert found_archived[0].status == ActivityStatus.COMPLETED.value

    # 5. Reopen before expiry
    reopened = ProgressService.reopen_activity(
        db=db_session,
        household_id=hh.id,
        activity_id=act.id,
        actor=user,
        req=ActivityReopenRequest(expected_version=completed.version),
        now=now + timedelta(days=2),
    )
    db_session.commit()
    assert reopened.completed_at is None
    assert reopened.purge_eligible_at is None
    assert reopened.status in (ActivityStatus.PLANNED.value, ActivityStatus.IN_PROGRESS.value)

    # 6. Active listing now includes it again
    active_after_reopen, _ = ActivityService.list_activities(
        db=db_session,
        household_id=hh.id,
        actor_id=user.id,
        query=ActivityListQuery(),
    )
    assert any(a.id == act.id for a in active_after_reopen)

    # 7. Progress report history remains intact
    res = ProgressService.get_progress_history_and_summary(
        db=db_session,
        household_id=hh.id,
        activity_id=act.id,
        actor_id=user.id,
    )
    assert len(res.reports) == 1
    assert res.reports[0].amount == 15.0
    assert res.summary.total_duration_minutes == 15.0


def test_scenario_b_expiry_cleanup_and_replay_safety(db_session: Session, phase3d2_setup: dict):
    """
    Check B: Controlled clock expiry and cleanup:
    - Purge-eligible completed activity cleaned up along with derived focus & reports.
    - An active activity remains intact.
    - Replaying old applied proposal returns tombstone (is_purged=True, activity_id=None) and cannot recreate record.
    """
    now = utc_now()
    user = phase3d2_setup["user"]
    hh = phase3d2_setup["household"]
    child = phase3d2_setup["child"]

    # Active activity (should survive cleanup)
    active_act = Activity(
        household_id=hh.id,
        creator_user_id=user.id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=child.id,
        title="Ongoing Active Session",
        status=ActivityStatus.IN_PROGRESS.value,
        scheduled_date=now.date(),
        created_at=now - timedelta(days=50),
        version=1,
    )
    db_session.add(active_act)

    # Expired completed activity (completed 35 days ago, purge_eligible 5 days ago)
    comp_time = now - timedelta(days=35)
    expired_act = Activity(
        household_id=hh.id,
        creator_user_id=user.id,
        subject_type=SubjectType.CHILD.value,
        subject_child_id=child.id,
        title="Expired Nebulizer Routine",
        status=ActivityStatus.COMPLETED.value,
        scheduled_date=comp_time.date(),
        created_at=comp_time,
        updated_at=comp_time,
        completed_at=comp_time,
        purge_eligible_at=comp_time + timedelta(days=30),
        version=1,
    )
    db_session.add(expired_act)
    db_session.flush()

    # Progress report on expired activity
    rep = ActivityProgressReport(
        activity_id=expired_act.id,
        household_id=hh.id,
        actor_user_id=user.id,
        progress_kind=ProgressKind.DURATION.value,
        amount=25.0,
        unit=ProgressUnit.MINUTES.value,
        status=ProgressStatus.ACTIVE.value,
        occurrence_time=comp_time,
    )
    db_session.add(rep)

    # Workflow & Proposal applied on expired activity
    wf = AssistantWorkflow(
        household_id=hh.id,
        actor_user_id=user.id,
        status=AssistantWorkflowState.APPLIED.value,
        revision=1,
        initial_text="Complete nebulizer routine",
        timezone="UTC",
        reference_timestamp=comp_time,
        expires_at=now + timedelta(days=1),
    )
    db_session.add(wf)
    db_session.flush()

    prop = AssistantProposal(
        workflow_id=wf.id,
        household_id=hh.id,
        actor_user_id=user.id,
        operation="update",
        target_activity_id=expired_act.id,
        applied_activity_id=expired_act.id,
        proposed_changes={"title": "Expired Nebulizer Routine Updated"},
        before_state={"title": expired_act.title},
        status=AssistantProposalState.APPLIED.value,
        expires_at=now + timedelta(days=1),
    )
    db_session.add(prop)
    db_session.commit()

    active_act_id = active_act.id
    expired_act_id = expired_act.id
    rep_id = rep.id
    prop_id = prop.id

    # Run controlled purge
    stats = RetentionCleanupService.purge_eligible_activities(
        db=db_session,
        household_id=hh.id,
    )
    assert stats.purged_activities_count == 1

    # Active activity remains intact
    assert db_session.execute(select(Activity).where(Activity.id == active_act_id)).scalar_one_or_none() is not None

    # Expired activity and progress report are deleted
    assert db_session.execute(select(Activity).where(Activity.id == expired_act_id)).scalar_one_or_none() is None
    assert db_session.execute(select(ActivityProgressReport).where(ActivityProgressReport.id == rep_id)).scalar_one_or_none() is None

    # Proposal replay returns safe tombstone without recreating the record
    replay_res: ProposalApplyResponse = WorkflowService.apply_proposal(
        db=db_session,
        household_id=hh.id,
        proposal_id=prop_id,
        actor=user,
        expected_revision=1,
    )
    assert replay_res.is_purged is True
    assert replay_res.activity_id is None
    # No duplicate activity recreated
    assert db_session.execute(select(Activity).where(Activity.id == expired_act_id)).scalar_one_or_none() is None


@pytest.mark.anyio
async def test_scenario_c_cleanup_worker_callback_and_lifecycle():
    """
    Check C: Cleanup execution check:
    The background cleanup worker executes bounded iteration and can be started and stopped cleanly.
    """
    # 1. Direct synchronous execution callback runs cleanly
    stats = run_cleanup_iteration(batch_size=5, max_total=10)
    assert stats.dry_run is False
    assert len(stats.errors) == 0

    # 2. Worker startup and graceful cancellation
    start_retention_worker()
    # Allow a brief moment for the worker task to initiate
    await asyncio.sleep(0.05)
    await stop_retention_worker()
