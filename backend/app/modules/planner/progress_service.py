"""
Activity Progress & Lifecycle Service (Phase 3C.1).

Responsibilities:
- Self-reported progress recording (duration, counts) distinct from lifecycle status or telemetry.
- Strict authorization: verifies household membership, subject ownership, child guardianship, and adult privacy.
- Separation of permissions: can_view_activity vs can_report_progress.
- Additive amount accumulation vs immutable correction chaining.
- Explicit completion and reopening lifecycle transitions with authoritative audit timestamps:
  * completed_at
  * purge_eligible_at (completed_at + 30 days)
  * Reopening clears purge_eligible_at while preserving progress history.
- Idempotent request replay and concurrency safety via optimistic versions.
- Domain event logging for progress_reported, progress_corrected, activity_completed, activity_reopened.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.households.models import ChildProfile, GuardianRelationship, Membership, PrivacyPreference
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
from app.modules.planner.schemas import (
    ActivityCompleteRequest,
    ActivityReopenRequest,
    ActivityStatusEnum,
    ProgressCorrectionRequest,
    ProgressKindEnum,
    ProgressListResponse,
    ProgressReportRequest,
    ProgressReportResponse,
    ProgressStatusEnum,
    ProgressSummary,
    ProgressUnitEnum,
)
from app.modules.planner.service import ActivityService

logger = logging.getLogger(__name__)

PURGE_ELIGIBILITY_DAYS = 30


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class ProgressService:
    @classmethod
    def can_report_progress(cls, db: Session, activity: Activity, actor_id: uuid.UUID) -> bool:
        """
        Write/Report permission:
        - If actor is the creator or the adult subject: allowed.
        - If subject is a child: allowed ONLY if actor is an active guardian of that child.
        - If subject is another adult: strictly forbidden (only the subject adult can self-report their progress).
        """
        if activity.subject_type == SubjectType.ADULT.value and activity.subject_user_id == actor_id:
            return True
        if activity.creator_user_id == actor_id and (activity.subject_user_id is None or activity.subject_user_id == actor_id):
            return True

        if activity.subject_type == SubjectType.CHILD.value and activity.subject_child_id:
            guardian = db.execute(
                select(GuardianRelationship).where(
                    GuardianRelationship.child_id == activity.subject_child_id,
                    GuardianRelationship.user_id == actor_id,
                    GuardianRelationship.status == "active",
                )
            ).scalar_one_or_none()
            return guardian is not None

        return False

    @classmethod
    def report_progress(
        cls,
        db: Session,
        household_id: uuid.UUID,
        activity_id: uuid.UUID,
        actor: User,
        req: ProgressReportRequest,
        idempotency_key: str | None = None,
        now: datetime | None = None,
    ) -> tuple[ActivityProgressReport, bool]:
        """
        Records an additive progress report for an activity.
        Enforces idempotency replay and strict domain validation.
        """
        current_time = ensure_utc(now) or utc_now()
        ActivityService.verify_active_membership(db, household_id, actor.id)

        # 1. Idempotency Check
        payload_hash = None
        if idempotency_key:
            payload_dict = {
                "activity_id": str(activity_id),
                "progress_kind": req.progress_kind.value,
                "amount": req.amount,
                "unit": req.unit.value,
                "occurrence_time": req.occurrence_time.isoformat() if req.occurrence_time else None,
                "note": req.note,
            }
            payload_hash = hashlib.sha256(
                json.dumps(payload_dict, sort_keys=True).encode("utf-8")
            ).hexdigest()

            idem = db.execute(
                select(ActivityIdempotency).where(
                    ActivityIdempotency.household_id == household_id,
                    ActivityIdempotency.actor_user_id == actor.id,
                    ActivityIdempotency.operation == "report_progress",
                    ActivityIdempotency.idempotency_key == idempotency_key,
                )
            ).scalar_one_or_none()

            if idem:
                if idem.payload_hash != payload_hash:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key reused with different payload.",
                    )
                # Replay existing report
                existing_report = db.get(ActivityProgressReport, idem.activity_id)
                if existing_report:
                    return existing_report, True
                else:
                    raise HTTPException(
                        status_code=status.HTTP_410_GONE,
                        detail="Operation was previously applied, but the progress report was purged under retention policy.",
                    )

        # 2. Lock & Validate Activity
        activity = db.execute(
            select(Activity)
            .where(
                Activity.id == activity_id,
                Activity.household_id == household_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not activity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        if not cls.can_report_progress(db, activity, actor.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to report progress for this activity.",
            )

        # Invariant: Progress cannot be reported for cancelled activities
        if activity.status == ActivityStatus.CANCELLED.value:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Cannot report progress on a cancelled activity.",
            )

        # Invariant: Validate occurrence time
        occ_time = ensure_utc(req.occurrence_time) or current_time
        if occ_time > current_time + timedelta(hours=1):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Occurrence time cannot be in the future.",
            )

        # Invariant: Validate unit matches progress_kind
        cls._validate_unit_for_kind(req.progress_kind, req.unit)

        # Invariant: If activity was planned, reporting progress automatically marks it in_progress
        if activity.status == ActivityStatus.PLANNED.value:
            activity.status = ActivityStatus.IN_PROGRESS.value
            activity.version += 1
            activity.updated_at = current_time

        # 3. Create Progress Report
        report = ActivityProgressReport(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            progress_kind=req.progress_kind.value,
            amount=req.amount,
            unit=req.unit.value,
            occurrence_time=occ_time,
            note=req.note,
            status=ProgressStatus.ACTIVE.value,
            version=1,
            created_at=current_time,
            updated_at=current_time,
        )
        db.add(report)
        db.flush()

        # 4. Write Domain Event
        event_payload = json.dumps(
            {
                "report_id": str(report.id),
                "progress_kind": report.progress_kind,
                "amount": report.amount,
                "unit": report.unit,
                "occurrence_time": report.occurrence_time.isoformat(),
                "note": report.note,
            }
        )
        event = ActivityEvent(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            event_type="progress_reported",
            payload=event_payload,
            created_at=current_time,
        )
        db.add(event)

        # 5. Record Idempotency
        if idempotency_key and payload_hash:
            idem = ActivityIdempotency(
                household_id=household_id,
                actor_user_id=actor.id,
                operation="report_progress",
                idempotency_key=idempotency_key,
                payload_hash=payload_hash,
                activity_id=report.id,  # store report id in activity_id column
                created_at=current_time,
            )
            db.add(idem)

        db.flush()
        return report, False

    @classmethod
    def correct_progress(
        cls,
        db: Session,
        household_id: uuid.UUID,
        activity_id: uuid.UUID,
        report_id: uuid.UUID,
        actor: User,
        req: ProgressCorrectionRequest,
        now: datetime | None = None,
    ) -> ActivityProgressReport:
        """
        Corrects an existing progress report.
        Marks original report as 'corrected', links corrected_by_id, and creates replacement report.
        """
        current_time = ensure_utc(now) or utc_now()
        ActivityService.verify_active_membership(db, household_id, actor.id)

        # Fetch activity with lock
        activity = db.execute(
            select(Activity)
            .where(
                Activity.id == activity_id,
                Activity.household_id == household_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not activity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        if not cls.can_report_progress(db, activity, actor.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to correct progress for this activity.",
            )

        # Fetch target progress report with lock
        target_report = db.execute(
            select(ActivityProgressReport)
            .where(
                ActivityProgressReport.id == report_id,
                ActivityProgressReport.activity_id == activity.id,
                ActivityProgressReport.household_id == household_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not target_report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Progress report not found.",
            )

        # Verify version and status
        if target_report.version != req.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Progress report version conflict (expected {req.expected_version}, current is {target_report.version}).",
            )

        if target_report.status == ProgressStatus.CORRECTED.value:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This progress report has already been corrected and cannot be modified again directly.",
            )

        # Validate unit for existing kind
        kind = ProgressKindEnum(target_report.progress_kind)
        cls._validate_unit_for_kind(kind, req.unit)

        occ_time = ensure_utc(req.occurrence_time) or ensure_utc(target_report.occurrence_time)
        if occ_time and occ_time > current_time + timedelta(hours=1):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Occurrence time cannot be in the future.",
            )

        # Create new replacement report
        new_report = ActivityProgressReport(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            progress_kind=target_report.progress_kind,
            amount=req.amount,
            unit=req.unit.value,
            occurrence_time=occ_time,
            note=req.note or target_report.note,
            status=ProgressStatus.ACTIVE.value,
            version=1,
            correction_of_id=target_report.id,
            created_at=current_time,
            updated_at=current_time,
        )
        db.add(new_report)
        db.flush()

        # Update target report
        target_report.status = ProgressStatus.CORRECTED.value
        target_report.corrected_by_id = new_report.id
        target_report.updated_at = current_time
        db.flush()

        # Write Domain Event
        event_payload = json.dumps(
            {
                "original_report_id": str(target_report.id),
                "corrected_report_id": str(new_report.id),
                "old_amount": target_report.amount,
                "old_unit": target_report.unit,
                "new_amount": new_report.amount,
                "new_unit": new_report.unit,
                "reason": req.correction_reason,
            }
        )
        event = ActivityEvent(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            event_type="progress_corrected",
            payload=event_payload,
            created_at=current_time,
        )
        db.add(event)
        db.flush()

        return new_report

    @classmethod
    def get_progress_history_and_summary(
        cls,
        db: Session,
        household_id: uuid.UUID,
        activity_id: uuid.UUID,
        actor_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> ProgressListResponse:
        """
        Retrieves paginated progress reports and computes effective active summary.
        """
        ActivityService.verify_active_membership(db, household_id, actor_id)

        activity = db.get(Activity, activity_id)
        if not activity or activity.household_id != household_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        pe = ensure_utc(activity.purge_eligible_at)
        if pe and pe <= utc_now():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        if not ActivityService.can_view_activity(db, activity, actor_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        # Query all active reports for effective aggregate
        active_reports = db.execute(
            select(ActivityProgressReport)
            .where(
                ActivityProgressReport.activity_id == activity.id,
                ActivityProgressReport.status == ProgressStatus.ACTIVE.value,
            )
        ).scalars().all()

        total_duration_minutes = 0.0
        total_count = 0.0
        count_unit = None

        for r in active_reports:
            if r.progress_kind == ProgressKind.DURATION.value:
                # convert hours to minutes if necessary
                if r.unit == ProgressUnit.HOURS.value:
                    total_duration_minutes += r.amount * 60.0
                else:
                    total_duration_minutes += r.amount
            elif r.progress_kind == ProgressKind.COUNT.value:
                total_count += r.amount
                if not count_unit:
                    count_unit = r.unit

        summary = ProgressSummary(
            activity_id=activity.id,
            total_duration_minutes=round(total_duration_minutes, 2),
            total_count=round(total_count, 2),
            count_unit=count_unit,
            active_reports_count=len(active_reports),
            is_completed=(activity.status == ActivityStatus.COMPLETED.value),
            completed_at=activity.completed_at,
        )

        # Query paginated full history (including corrected records for traceability)
        total_reports_count = db.scalar(
            select(func.count(ActivityProgressReport.id))
            .where(ActivityProgressReport.activity_id == activity.id)
        ) or 0

        paged_reports = db.execute(
            select(ActivityProgressReport)
            .where(ActivityProgressReport.activity_id == activity.id)
            .order_by(ActivityProgressReport.created_at.desc())
            .offset(offset)
            .limit(limit)
        ).scalars().all()

        return ProgressListResponse(
            activity_id=activity.id,
            summary=summary,
            reports=[ProgressReportResponse.model_validate(r) for r in paged_reports],
            total_count=total_reports_count,
        )

    @classmethod
    def complete_activity(
        cls,
        db: Session,
        household_id: uuid.UUID,
        activity_id: uuid.UUID,
        actor: User,
        req: ActivityCompleteRequest,
        now: datetime | None = None,
    ) -> Activity:
        """
        Explicitly marks an activity as completed.
        Sets completed_at and purge_eligible_at (completed_at + 30 days).
        Idempotent: if already completed, does not reset completed_at or duplicate events.
        """
        current_time = ensure_utc(now) or utc_now()
        ActivityService.verify_active_membership(db, household_id, actor.id)

        activity = db.execute(
            select(Activity)
            .where(
                Activity.id == activity_id,
                Activity.household_id == household_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not activity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        if not cls.can_report_progress(db, activity, actor.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to complete this activity.",
            )

        # Idempotency check: if already completed, return existing state
        if activity.status == ActivityStatus.COMPLETED.value:
            return activity

        if activity.version != req.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Activity version conflict (expected {req.expected_version}, current is {activity.version}).",
            )

        completion_instant = ensure_utc(req.completion_time) or current_time
        activity.status = ActivityStatus.COMPLETED.value
        activity.completed_at = completion_instant
        activity.purge_eligible_at = completion_instant + timedelta(days=PURGE_ELIGIBILITY_DAYS)
        activity.version += 1
        activity.updated_at = current_time

        # Event
        event_payload = json.dumps(
            {
                "completed_at": completion_instant.isoformat(),
                "purge_eligible_at": activity.purge_eligible_at.isoformat(),
            }
        )
        event = ActivityEvent(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            event_type="activity_completed",
            payload=event_payload,
            created_at=current_time,
        )
        db.add(event)
        db.flush()

        return activity

    @classmethod
    def reopen_activity(
        cls,
        db: Session,
        household_id: uuid.UUID,
        activity_id: uuid.UUID,
        actor: User,
        req: ActivityReopenRequest,
        now: datetime | None = None,
    ) -> Activity:
        """
        Reopens a completed activity before purge.
        Clears purge_eligible_at, transitions status to planned or in_progress, and preserves progress history.
        """
        current_time = ensure_utc(now) or utc_now()
        ActivityService.verify_active_membership(db, household_id, actor.id)

        activity = db.execute(
            select(Activity)
            .where(
                Activity.id == activity_id,
                Activity.household_id == household_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not activity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        if not cls.can_report_progress(db, activity, actor.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to reopen this activity.",
            )

        # Invariant: can only reopen completed activities
        if activity.status != ActivityStatus.COMPLETED.value:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Cannot reopen an activity with status '{activity.status}'. Only completed activities can be reopened.",
            )

        # Invariant: cannot reopen an activity that has reached or passed its purge eligibility deadline
        pe = ensure_utc(activity.purge_eligible_at)
        if pe and pe <= current_time:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Activity has reached its retention deadline and can no longer be reopened.",
            )

        if activity.version != req.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Activity version conflict (expected {req.expected_version}, current is {activity.version}).",
            )

        # Invariant: target status must be planned or in_progress
        target_status = req.target_status.value
        if target_status not in (ActivityStatus.PLANNED.value, ActivityStatus.IN_PROGRESS.value):
            target_status = ActivityStatus.PLANNED.value

        old_completed_at = activity.completed_at
        activity.status = target_status
        activity.completed_at = None
        activity.purge_eligible_at = None
        activity.version += 1
        activity.updated_at = current_time

        # Event
        event_payload = json.dumps(
            {
                "previous_completed_at": old_completed_at.isoformat() if old_completed_at else None,
                "reopened_status": target_status,
            }
        )
        event = ActivityEvent(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            event_type="activity_reopened",
            payload=event_payload,
            created_at=current_time,
        )
        db.add(event)
        db.flush()

        return activity

    @classmethod
    def _validate_unit_for_kind(cls, kind: ProgressKindEnum, unit: ProgressUnitEnum) -> None:
        duration_units = {ProgressUnitEnum.MINUTES, ProgressUnitEnum.HOURS}
        count_units = {
            ProgressUnitEnum.REPETITIONS,
            ProgressUnitEnum.STEPS,
            ProgressUnitEnum.KM,
            ProgressUnitEnum.METERS,
            ProgressUnitEnum.SESSIONS,
        }

        if kind == ProgressKindEnum.DURATION and unit not in duration_units:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unit '{unit.value}' is not valid for progress kind 'duration'. Allowed units: minutes, hours.",
            )
        if kind == ProgressKindEnum.COUNT and unit not in count_units:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unit '{unit.value}' is not valid for progress kind 'count'. Allowed units: repetitions, steps, km, meters, sessions.",
            )
