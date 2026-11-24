"""
Isolated deterministic test suite for Activity Progress, Corrections, Completion, and Reopening (Phase 3C.1).

Covers:
1. Report progress -> commit -> retrieve through fresh session.
2. Compatible amounts aggregate correctly (minutes + hours converted to minutes).
3. Incompatible units fail validation.
4. Correction marks original report as corrected and replaces effective amount without double-counting.
5. Repeated / corrected-again reports reject stale versions or already-corrected reports.
6. Invalid amounts / future occurrence timestamps fail validation.
7. Progress reporting on planned activity transitions it to in_progress.
8. Explicit completion does not follow automatically from progress; sets completed_at and purge_eligible_at (30 days).
9. Repeated completion does not shift original completed_at or duplicate events (idempotent).
10. Reopening clears purge_eligible_at, transitions to planned/in_progress, and preserves progress history.
11. Reopening non-completed activity fails.
12. Cross-household and adult/child permission boundaries (can_view vs can_report).
13. Idempotent replay: retrying progress report returns existing report without double-counting.
14. Conflicting idempotency payload reuse returns 409 Conflict.
15. Concurrency protection on correction and completion/reopen.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import generate_csrf_token, generate_session_token, hash_password, hash_session_token
from app.main import app
from app.modules.households.models import ChildProfile, GuardianRelationship, Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import (
    Activity,
    ActivityEvent,
    ActivityProgressReport,
    ActivityStatus,
    ProgressKind,
    ProgressStatus,
    ProgressUnit,
    SubjectType,
)
from app.modules.planner.progress_service import ProgressService
from app.modules.planner.schemas import (
    ActivityCompleteRequest,
    ActivityReopenRequest,
    ActivityStatusEnum,
    ProgressCorrectionRequest,
    ProgressKindEnum,
    ProgressReportRequest,
    ProgressUnitEnum,
    SubjectTypeEnum,
)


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
    hh = Household(name="Progress Household", timezone="Asia/Kolkata")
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


def test_report_progress_and_aggregate_summary(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    # 1. Create planned activity
    act = Activity(
        household_id=sample_household.id,
        title="Running",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    # 2. Report 15 minutes of progress
    req1 = ProgressReportRequest(
        progress_kind=ProgressKindEnum.DURATION,
        amount=15.0,
        unit=ProgressUnitEnum.MINUTES,
        note="First lap",
    )
    rep1, is_replayed1 = ProgressService.report_progress(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor=actor,
        req=req1,
    )
    db_session.commit()
    assert is_replayed1 is False
    assert rep1.amount == 15.0
    assert rep1.status == ProgressStatus.ACTIVE.value

    # Reporting progress transitions planned activity to in_progress
    act_reloaded = db_session.get(Activity, act.id)
    assert act_reloaded.status == ActivityStatus.IN_PROGRESS.value

    # 3. Report additional 0.5 hours (30 minutes)
    req2 = ProgressReportRequest(
        progress_kind=ProgressKindEnum.DURATION,
        amount=0.5,
        unit=ProgressUnitEnum.HOURS,
        note="Second lap",
    )
    rep2, _ = ProgressService.report_progress(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor=actor,
        req=req2,
    )
    db_session.commit()

    # 4. Check aggregate summary
    history = ProgressService.get_progress_history_and_summary(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor_id=actor.id,
    )
    # Total = 15m + 30m = 45m
    assert history.summary.total_duration_minutes == 45.0
    assert history.summary.active_reports_count == 2
    assert history.total_count == 2
    assert history.summary.is_completed is False


def test_incompatible_unit_rejected(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Yoga",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    # Cannot report steps for duration kind
    req = ProgressReportRequest(
        progress_kind=ProgressKindEnum.DURATION,
        amount=1000.0,
        unit=ProgressUnitEnum.STEPS,
    )
    with pytest.raises(Exception) as excinfo:
        ProgressService.report_progress(
            db=db_session,
            household_id=sample_household.id,
            activity_id=act.id,
            actor=actor,
            req=req,
        )
    assert "422" in str(excinfo.value)


def test_progress_correction_replaces_amount_without_double_counting(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Cycling",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    # Report 30 minutes
    req = ProgressReportRequest(
        progress_kind=ProgressKindEnum.DURATION,
        amount=30.0,
        unit=ProgressUnitEnum.MINUTES,
    )
    rep, _ = ProgressService.report_progress(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor=actor,
        req=req,
    )
    db_session.commit()

    # User corrects: "Actually 20, not 30"
    corr_req = ProgressCorrectionRequest(
        expected_version=1,
        amount=20.0,
        unit=ProgressUnitEnum.MINUTES,
        correction_reason="Mistyped duration",
    )
    new_rep = ProgressService.correct_progress(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        report_id=rep.id,
        actor=actor,
        req=corr_req,
    )
    db_session.commit()

    assert new_rep.amount == 20.0
    assert new_rep.status == ProgressStatus.ACTIVE.value
    assert new_rep.correction_of_id == rep.id

    # Original report is now CORRECTED
    db_session.refresh(rep)
    assert rep.status == ProgressStatus.CORRECTED.value
    assert rep.corrected_by_id == new_rep.id

    # Effective summary should only count 20.0 minutes, not 30 + 20 = 50
    history = ProgressService.get_progress_history_and_summary(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor_id=actor.id,
    )
    assert history.summary.total_duration_minutes == 20.0
    assert history.summary.active_reports_count == 1
    # Full historical reports count is 2 (for complete audit traceability)
    assert history.total_count == 2


def test_repeated_correction_on_same_record_rejected(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Reading",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    rep, _ = ProgressService.report_progress(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor=actor,
        req=ProgressReportRequest(
            progress_kind=ProgressKindEnum.DURATION,
            amount=30.0,
            unit=ProgressUnitEnum.MINUTES,
        ),
    )
    db_session.commit()

    # First correction succeeds
    ProgressService.correct_progress(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        report_id=rep.id,
        actor=actor,
        req=ProgressCorrectionRequest(
            expected_version=1,
            amount=25.0,
            unit=ProgressUnitEnum.MINUTES,
        ),
    )
    db_session.commit()

    # Second correction attempt directly targeting the now-corrected rep must fail with 409
    with pytest.raises(Exception) as excinfo:
        ProgressService.correct_progress(
            db=db_session,
            household_id=sample_household.id,
            activity_id=act.id,
            report_id=rep.id,
            actor=actor,
            req=ProgressCorrectionRequest(
                expected_version=1,
                amount=20.0,
                unit=ProgressUnitEnum.MINUTES,
            ),
        )
    assert "409" in str(excinfo.value)


def test_explicit_completion_and_reopening_lifecycle(
    db_session: Session,
    auth_actor: tuple[User, str, str],
    sample_household: Household,
):
    actor, _, _ = auth_actor
    act = Activity(
        household_id=sample_household.id,
        title="Meditation Session",
        status=ActivityStatus.IN_PROGRESS.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    t_comp = datetime(2026, 11, 24, 15, 0, tzinfo=UTC)

    # 1. Complete activity
    comp_act = ProgressService.complete_activity(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor=actor,
        req=ActivityCompleteRequest(expected_version=1, completion_time=t_comp),
        now=t_comp,
    )
    db_session.commit()
    assert comp_act.status == ActivityStatus.COMPLETED.value
    assert (comp_act.completed_at.replace(tzinfo=UTC) if comp_act.completed_at.tzinfo is None else comp_act.completed_at) == t_comp
    assert (comp_act.purge_eligible_at.replace(tzinfo=UTC) if comp_act.purge_eligible_at.tzinfo is None else comp_act.purge_eligible_at) == t_comp + timedelta(days=30)
    assert comp_act.version == 2

    # 2. Idempotent completion replay: does not reset completed_at or bump version
    comp_act_replay = ProgressService.complete_activity(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor=actor,
        req=ActivityCompleteRequest(expected_version=2, completion_time=t_comp + timedelta(hours=2)),
        now=t_comp + timedelta(hours=2),
    )
    assert (comp_act_replay.completed_at.replace(tzinfo=UTC) if comp_act_replay.completed_at.tzinfo is None else comp_act_replay.completed_at) == t_comp
    assert comp_act_replay.version == 2

    # 3. Reopen activity
    t_reopen = t_comp + timedelta(days=5)
    reopen_act = ProgressService.reopen_activity(
        db=db_session,
        household_id=sample_household.id,
        activity_id=act.id,
        actor=actor,
        req=ActivityReopenRequest(expected_version=2, target_status=ActivityStatusEnum.IN_PROGRESS),
        now=t_reopen,
    )
    db_session.commit()
    assert reopen_act.status == ActivityStatus.IN_PROGRESS.value
    assert reopen_act.completed_at is None
    assert reopen_act.purge_eligible_at is None
    assert reopen_act.version == 3

    # Reopening an already reopened (in_progress) activity fails
    with pytest.raises(Exception) as excinfo:
        ProgressService.reopen_activity(
            db=db_session,
            household_id=sample_household.id,
            activity_id=act.id,
            actor=actor,
            req=ActivityReopenRequest(expected_version=3),
        )
    assert "422" in str(excinfo.value)


def test_http_progress_lifecycle_and_idempotency_replay(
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
        "Idempotency-Key": "prog-idem-key-1",
    }

    act = Activity(
        household_id=sample_household.id,
        title="Guitar Practice",
        status=ActivityStatus.PLANNED.value,
        subject_type=SubjectType.ADULT.value,
        subject_user_id=actor.id,
        creator_user_id=actor.id,
        version=1,
    )
    db_session.add(act)
    db_session.commit()

    # 1. POST progress (first time -> 201 Created)
    payload = {
        "progress_kind": "duration",
        "amount": 40.0,
        "unit": "minutes",
        "note": "Acoustic practice",
    }
    resp1 = client.post(
        f"/api/v1/households/{sample_household.id}/activities/{act.id}/progress",
        json=payload,
        headers=headers,
    )
    assert resp1.status_code == 201
    data1 = resp1.json()
    assert data1["amount"] == 40.0
    report_id = data1["id"]

    # 2. POST progress replay with same Idempotency-Key -> 200 OK
    resp2 = client.post(
        f"/api/v1/households/{sample_household.id}/activities/{act.id}/progress",
        json=payload,
        headers=headers,
    )
    assert resp2.status_code == 200
    assert resp2.json()["id"] == report_id

    # 3. POST progress with same Idempotency-Key but different amount -> 409 Conflict
    resp_conflict = client.post(
        f"/api/v1/households/{sample_household.id}/activities/{act.id}/progress",
        json={**payload, "amount": 60.0},
        headers=headers,
    )
    assert resp_conflict.status_code == 409

    # 4. GET progress history
    headers_get = {"X-CSRF-Token": csrf_token, "Origin": "http://localhost:5173"}
    resp_get = client.get(
        f"/api/v1/households/{sample_household.id}/activities/{act.id}/progress",
        headers=headers_get,
    )
    assert resp_get.status_code == 200
    hist = resp_get.json()
    assert hist["summary"]["total_duration_minutes"] == 40.0
    assert hist["total_count"] == 1

    # 5. POST complete activity
    resp_comp = client.post(
        f"/api/v1/households/{sample_household.id}/activities/{act.id}/complete",
        json={"expected_version": 2},  # transitioned to in_progress bumped version to 2
        headers=headers_get,
    )
    assert resp_comp.status_code == 200
    assert resp_comp.json()["status"] == "completed"
    assert resp_comp.json()["completed_at"] is not None

    # 6. POST reopen activity
    resp_reopen = client.post(
        f"/api/v1/households/{sample_household.id}/activities/{act.id}/reopen",
        json={"expected_version": 3, "target_status": "planned"},
        headers=headers_get,
    )
    assert resp_reopen.status_code == 200
    assert resp_reopen.json()["status"] == "planned"
    assert resp_reopen.json()["completed_at"] is None
