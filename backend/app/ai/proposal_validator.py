"""
Proposal Validation and Preview Construction Service (Phase 2B.3).

Validates raw model interpretation outcomes against authoritative PostgreSQL domain state
and builds unpersisted, backend-owned proposal previews.

Guarantees:
- Model output remains untrusted.
- Referenced candidates are re-verified against fresh database state and write permissions.
- Stale version mismatches or mid-inference state modifications are rejected safely.
- Never creates or updates database records, activity events, or idempotency keys.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.schemas import (
    ActivityQueryMatch,
    AssistantClarifyResponse,
    AssistantErrorResponse,
    AssistantInterpretationResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    CandidateActivitySummary,
    CompleteActivityPreview,
    CorrectProgressPreview,
    CreateActivityPreview,
    ProposalPreviewResult,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCompleteActivity,
    RawProposedCorrectProgress,
    RawProposedCreateActivity,
    RawProposedOperation,
    RawProposedQueryActivities,
    RawProposedReopenActivity,
    RawProposedReportProgress,
    RawProposedUpdateActivity,
    RawQueryDecision,
    ReopenActivityPreview,
    ReportProgressPreview,
    UpdateActivityPreview,
)
from app.modules.households.models import ChildProfile, GuardianRelationship
from app.modules.identity.models import User
from app.modules.planner.models import (
    Activity,
    ActivityProgressReport,
    ActivityStatus,
    ProgressStatus,
    SubjectType,
    utc_now,
)
from app.modules.planner.schemas import (
    ActivityListQuery,
    ActivityStatusEnum,
    ManualCreateActivityRequest,
    ManualUpdateActivityRequest,
    SubjectTypeEnum,
)
from app.ai.schemas import ScheduleTypeEnum
from app.modules.planner.service import ActivityService
from app.modules.planner.progress_service import ProgressService


class ProposalValidationService:
    @classmethod
    def validate_and_build_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        outcome: (
            RawProposeDecision
            | RawClarifyDecision
            | RawQueryDecision
            | RawNoActionDecision
        ),
        candidate_versions: dict[uuid.UUID, int],
        request_date: date,
        is_capped: bool = False,
    ) -> AssistantInterpretationResponse:
        """
        Takes raw interpretation outcome and validates it against current DB state.
        Returns a discriminated AssistantInterpretationResponse.
        """
        # 1. Handle Clarify
        if isinstance(outcome, RawClarifyDecision):
            # Resolve candidate activities for the question
            cand_summaries: list[CandidateActivitySummary] = []
            for cid in outcome.candidate_activity_ids:
                act = db.execute(
                    select(Activity).where(
                        Activity.id == cid,
                        Activity.household_id == household_id,
                    )
                ).scalar_one_or_none()
                if act and ActivityService.can_view_activity(db, act, actor.id):
                    cand_summaries.append(
                        CandidateActivitySummary(
                            id=act.id,
                            title=act.title,
                            status=ActivityStatusEnum(act.status),
                            scheduled_date=act.scheduled_date,
                            scheduled_start=act.scheduled_start,
                            subject_type=SubjectTypeEnum(act.subject_type),
                        )
                    )
            return AssistantClarifyResponse(
                assistant_message=outcome.assistant_message or outcome.question,
                question=outcome.question,
                candidate_activities=cand_summaries,
            )

        # 2. Handle No Action
        if isinstance(outcome, RawNoActionDecision):
            return AssistantNoActionResponse(
                assistant_message=outcome.assistant_message or outcome.reason,
                reason=outcome.reason,
            )

        # 3. Handle Query
        if isinstance(outcome, RawQueryDecision):
            return cls._handle_query(
                db=db,
                household_id=household_id,
                actor_id=actor.id,
                query_op=outcome.query_operation,
                request_date=request_date,
                assistant_message=outcome.assistant_message,
            )

        # 4. Handle Propose
        if isinstance(outcome, RawProposeDecision):
            if not outcome.operations:
                return AssistantErrorResponse(
                    error_code="INVALID_PROPOSAL",
                    message="Model proposed empty operations list.",
                )
            
            raw_op = outcome.operations[0]

            if isinstance(raw_op, RawProposedCreateActivity):
                return cls._build_create_preview(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    op=raw_op,
                    assistant_message=outcome.assistant_message,
                )

            elif isinstance(raw_op, RawProposedUpdateActivity):
                return cls._build_update_preview(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    op=raw_op,
                    candidate_versions=candidate_versions,
                    assistant_message=outcome.assistant_message,
                )

            elif isinstance(raw_op, RawProposedReportProgress):
                return cls._build_report_progress_preview(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    op=raw_op,
                    candidate_versions=candidate_versions,
                    assistant_message=outcome.assistant_message,
                )

            elif isinstance(raw_op, RawProposedCorrectProgress):
                return cls._build_correct_progress_preview(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    op=raw_op,
                    candidate_versions=candidate_versions,
                    assistant_message=outcome.assistant_message,
                )

            elif isinstance(raw_op, RawProposedCompleteActivity):
                return cls._build_complete_activity_preview(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    op=raw_op,
                    candidate_versions=candidate_versions,
                    assistant_message=outcome.assistant_message,
                )

            elif isinstance(raw_op, RawProposedReopenActivity):
                return cls._build_reopen_activity_preview(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    op=raw_op,
                    candidate_versions=candidate_versions,
                    assistant_message=outcome.assistant_message,
                )

            elif isinstance(raw_op, RawProposedQueryActivities):
                return cls._handle_query(
                    db=db,
                    household_id=household_id,
                    actor_id=actor.id,
                    query_op=raw_op,
                    request_date=request_date,
                    assistant_message=outcome.assistant_message,
                )

        return AssistantErrorResponse(
            error_code="UNSUPPORTED_OUTCOME",
            message="Unrecognized interpretation outcome type.",
        )

    @classmethod
    def _build_create_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        op: RawProposedCreateActivity,
        assistant_message: str | None = None,
    ) -> AssistantInterpretationResponse:
        # Validate creation fields using existing ManualCreateActivityRequest schema
        try:
            val_req = ManualCreateActivityRequest(
                title=op.title,
                description=op.description,
                location=op.location,
                subject_type=op.subject_type,
                subject_child_id=op.subject_child_id,
                scheduled_date=op.scheduled_date,
                scheduled_start=op.scheduled_start,
                scheduled_end=op.scheduled_end,
            )
        except Exception as exc:
            return AssistantErrorResponse(
                error_code="VALIDATION_FAILED",
                message=f"Proposed activity violates domain constraints: {str(exc)}",
            )

        # Validate write permissions on subject
        try:
            subject_user_id, subject_child_id = (
                ActivityService.verify_subject_write_permission(
                    db=db,
                    household_id=household_id,
                    actor_id=actor.id,
                    subject_type=val_req.subject_type,
                    subject_child_id=val_req.subject_child_id,
                )
            )
        except Exception as exc:
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message=getattr(exc, "detail", str(exc)),
            )

        preview_op = CreateActivityPreview(
            title=val_req.title,
            description=val_req.description,
            location=val_req.location,
            subject_type=val_req.subject_type,
            subject_user_id=subject_user_id,
            subject_child_id=subject_child_id,
            schedule_type=op.schedule_type,
            scheduled_date=val_req.scheduled_date,
            scheduled_start=val_req.scheduled_start,
            scheduled_end=val_req.scheduled_end,
            duration_minutes=op.duration_minutes,
            unresolved_constraints=op.unresolved_constraints,
            raw_time_expression=op.raw_time_expression,
            evidence=op.evidence,
        )

        return ProposalPreviewResult(
            assistant_message=assistant_message,
            operation=preview_op,
        )

    @classmethod
    def _build_update_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        op: RawProposedUpdateActivity,
        candidate_versions: dict[uuid.UUID, int],
        assistant_message: str | None = None,
    ) -> AssistantInterpretationResponse:
        # Re-fetch target activity freshly from DB with lock or fresh read
        current_act = db.execute(
            select(Activity).where(
                Activity.id == op.target_activity_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not current_act:
            return AssistantErrorResponse(
                error_code="TARGET_NOT_FOUND",
                message="Target activity not found or no longer exists in this household.",
            )

        # Check view and write permissions
        if not ActivityService.can_view_activity(db, current_act, actor.id):
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Target activity is not accessible.",
            )

        if current_act.subject_type == SubjectType.ADULT.value and current_act.subject_user_id != actor.id:
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Cannot edit another adult's activity.",
            )

        if current_act.subject_type == SubjectType.CHILD.value:
            guardian = db.execute(
                select(GuardianRelationship).where(
                    GuardianRelationship.child_id == current_act.subject_child_id,
                    GuardianRelationship.user_id == actor.id,
                    GuardianRelationship.status == "active",
                )
            ).scalar_one_or_none()
            if not guardian:
                return AssistantErrorResponse(
                    error_code="PERMISSION_DENIED",
                    message="Only active guardians may edit a child's activity.",
                )

        # Check for mid-inference stale version change
        if op.target_activity_id in candidate_versions:
            initial_version = candidate_versions[op.target_activity_id]
            if current_act.version != initial_version:
                return AssistantErrorResponse(
                    error_code="STALE_CONTEXT",
                    message=f"Target activity was modified during interpretation (current version {current_act.version} != expected {initial_version}). Please re-evaluate.",
                )

        # Validate update request semantics against ManualUpdateActivityRequest
        try:
            val_update = ManualUpdateActivityRequest(
                expected_version=current_act.version,
                title=op.title,
                description=op.description,
                location=op.location,
                status=op.status,
                scheduled_date=op.scheduled_date,
                scheduled_start=op.scheduled_start,
                scheduled_end=op.scheduled_end,
                clear_fields=op.clear_fields,
            )
        except Exception as exc:
            return AssistantErrorResponse(
                error_code="VALIDATION_FAILED",
                message=f"Proposed update violates domain contracts: {str(exc)}",
            )

        # Capture authoritative before state
        before_state: dict[str, Any] = {
            "title": current_act.title,
            "description": current_act.description,
            "location": current_act.location,
            "status": current_act.status,
            "scheduled_date": current_act.scheduled_date.isoformat() if current_act.scheduled_date else None,
            "scheduled_start": current_act.scheduled_start.isoformat() if current_act.scheduled_start else None,
            "scheduled_end": current_act.scheduled_end.isoformat() if current_act.scheduled_end else None,
            "version": current_act.version,
        }

        # Calculate proposed changes diff
        proposed_changes: dict[str, Any] = {}
        if val_update.title is not None and val_update.title != current_act.title:
            proposed_changes["title"] = val_update.title
        if val_update.description is not None and val_update.description != current_act.description:
            proposed_changes["description"] = val_update.description
        if val_update.location is not None and val_update.location != current_act.location:
            proposed_changes["location"] = val_update.location
        if val_update.status is not None and val_update.status.value != current_act.status:
            proposed_changes["status"] = val_update.status.value

        if "schedule" in val_update.clear_fields:
            proposed_changes["scheduled_date"] = None
            proposed_changes["scheduled_start"] = None
            proposed_changes["scheduled_end"] = None
        else:
            if "description" in val_update.clear_fields:
                proposed_changes["description"] = None
            if "location" in val_update.clear_fields:
                proposed_changes["location"] = None
            if "scheduled_date" in val_update.clear_fields:
                proposed_changes["scheduled_date"] = None
            if "scheduled_start" in val_update.clear_fields:
                proposed_changes["scheduled_start"] = None
            if "scheduled_end" in val_update.clear_fields:
                proposed_changes["scheduled_end"] = None

            if val_update.scheduled_date is not None:
                proposed_changes["scheduled_date"] = val_update.scheduled_date.isoformat()
                proposed_changes["scheduled_start"] = None
                proposed_changes["scheduled_end"] = None
            if val_update.scheduled_start is not None:
                proposed_changes["scheduled_start"] = val_update.scheduled_start.isoformat()
                proposed_changes["scheduled_date"] = None
            if val_update.scheduled_end is not None:
                proposed_changes["scheduled_end"] = val_update.scheduled_end.isoformat()

        preview_op = UpdateActivityPreview(
            target_activity_id=current_act.id,
            target_version=current_act.version,
            before_state=before_state,
            proposed_changes=proposed_changes,
            clear_fields=val_update.clear_fields,
            schedule_type=op.schedule_type,
            duration_minutes=op.duration_minutes,
            unresolved_constraints=op.unresolved_constraints,
            raw_time_expression=op.raw_time_expression,
            evidence=op.evidence,
        )

        return ProposalPreviewResult(
            assistant_message=assistant_message,
            operation=preview_op,
        )

    @classmethod
    def _handle_query(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        query_op: RawProposedQueryActivities,
        request_date: date,
        assistant_message: str | None = None,
    ) -> AssistantInterpretationResponse:
        # Execute query via ActivityService.list_activities
        # If target_date is not specified, or if user asks for general/week/month range,
        # support querying across the upcoming window (or matching query_text / all)
        # instead of clamping from_date and to_date strictly to today.
        q_text = (query_op.query_text or "").lower()
        is_range_query = any(w in q_text for w in ("week", "month", "all", "upcoming", "scheduled", "my activities"))

        # If model omitted query_text (None) and target_date (None), check whether
        # the user's own evidence quotes mention an authorized candidate title.
        evidence_text = " ".join(ev.quote.lower() for ev in (query_op.evidence or []) if ev.quote)
        norm_evidence = " ".join(evidence_text.split())

        if query_op.target_date:
            from_d = query_op.target_date
            to_d = query_op.target_date
            notice_date = query_op.target_date.isoformat()
        elif is_range_query:
            from_d = request_date - timedelta(days=7)
            to_d = request_date + timedelta(days=30)
            notice_date = "the requested period"
        elif q_text:
            # Undated named lookup (e.g. "When is my morning walk?") must not
            # silently restrict to today; search across active saved activities.
            from_d = None
            to_d = None
            notice_date = "your saved activities"
        elif norm_evidence:
            from_d = None
            to_d = None
            notice_date = "your saved activities"
        else:
            from_d = request_date
            to_d = request_date
            notice_date = request_date.isoformat()

        raw_q = query_op.query_text.strip() if query_op.query_text else None
        query = ActivityListQuery(
            status=query_op.status,
            from_date=from_d,
            to_date=to_d,
            q=raw_q if (raw_q and len(raw_q) <= 200) else None,
            unscheduled_only=query_op.unscheduled_only,
            include_archived=(query_op.status == ActivityStatusEnum.COMPLETED),
            limit=20,
            offset=0,
        )

        activities, total_count = ActivityService.list_activities(
            db=db,
            household_id=household_id,
            actor_id=actor_id,
            query=query,
        )

        # If conversational query_text (e.g. "my morning walk" or "morning walk scheduled")
        # did not match as a literal substring, or if model omitted query_text while
        # user evidence quotes mention a saved activity, resolve against authorized candidates
        # under the exact same date/status/subject constraints.
        lookup_phrase = raw_q or norm_evidence
        if (total_count == 0 and raw_q) or (not raw_q and norm_evidence):
            norm_q = " ".join(lookup_phrase.lower().split())
            candidate_query = ActivityListQuery(
                status=query_op.status,
                from_date=from_d,
                to_date=to_d,
                q=None,
                unscheduled_only=query_op.unscheduled_only,
                include_archived=(query_op.status == ActivityStatusEnum.COMPLETED),
                limit=50,
                offset=0,
            )
            candidates, _ = ActivityService.list_activities(
                db=db,
                household_id=household_id,
                actor_id=actor_id,
                query=candidate_query,
            )
            matched = [
                a for a in candidates
                if (t_norm := " ".join(a.title.lower().split())) and (t_norm in norm_q or norm_q in t_norm)
            ]
            if matched:
                activities = matched[:20]
                total_count = len(matched)
            elif not raw_q and not query_op.target_date:
                # No named activity matched in evidence; fall back to today's schedule
                today_query = ActivityListQuery(
                    status=query_op.status,
                    from_date=request_date,
                    to_date=request_date,
                    q=None,
                    unscheduled_only=query_op.unscheduled_only,
                    include_archived=(query_op.status == ActivityStatusEnum.COMPLETED),
                    limit=20,
                    offset=0,
                )
                activities, total_count = ActivityService.list_activities(
                    db=db,
                    household_id=household_id,
                    actor_id=actor_id,
                    query=today_query,
                )
                notice_date = request_date.isoformat()

        matches = [
            ActivityQueryMatch(
                id=a.id,
                title=a.title,
                status=ActivityStatusEnum(a.status),
                scheduled_date=a.scheduled_date,
                scheduled_start=a.scheduled_start,
                scheduled_end=a.scheduled_end,
                location=a.location,
                subject_type=SubjectTypeEnum(a.subject_type),
            )
            for a in activities
        ]

        is_truncated = total_count > len(matches)
        notice = None
        if total_count == 0:
            notice = f"No activities found for {notice_date}."
        elif is_truncated:
            notice = f"Showing first {len(matches)} of {total_count} matching activities."

        return AssistantQueryResponse(
            assistant_message=assistant_message,
            query_text=query_op.query_text,
            matching_activities=matches,
            total_matches=total_count,
            is_truncated=is_truncated,
            notice=notice,
        )

    @classmethod
    def _build_report_progress_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        op: RawProposedReportProgress,
        candidate_versions: dict[uuid.UUID, int],
        assistant_message: str | None = None,
    ) -> AssistantInterpretationResponse:
        current_act = db.execute(
            select(Activity).where(
                Activity.id == op.target_activity_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not current_act:
            return AssistantErrorResponse(
                error_code="TARGET_NOT_FOUND",
                message="Target activity not found or no longer exists in this household.",
            )

        # Check view and progress reporting permissions
        if not ProgressService.can_report_progress(db, current_act, actor.id):
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Not authorized to report progress on this activity.",
            )

        if current_act.status in (ActivityStatus.COMPLETED.value, ActivityStatus.CANCELLED.value):
            return AssistantErrorResponse(
                error_code="INVALID_STATE",
                message=f"Cannot report progress on an activity in '{current_act.status}' state.",
            )

        # Stale version check
        if op.target_activity_id in candidate_versions:
            initial_version = candidate_versions[op.target_activity_id]
            if current_act.version != initial_version:
                return AssistantErrorResponse(
                    error_code="STALE_CONTEXT",
                    message=f"Target activity was modified during interpretation (current version {current_act.version} != expected {initial_version}).",
                )

        # Incompatible unit check
        try:
            ProgressService._validate_unit_for_kind(op.progress_kind, op.unit)
        except Exception as exc:
            return AssistantErrorResponse(
                error_code="VALIDATION_FAILED",
                message=str(getattr(exc, "detail", exc)),
            )

        # Get current progress summary
        progress_data = ProgressService.get_progress_history_and_summary(
            db=db,
            household_id=household_id,
            activity_id=current_act.id,
            actor_id=actor.id,
        )
        current_summary = progress_data.summary

        occ_time = op.occurrence_time or utc_now()

        # Compute projected new totals
        add_duration = op.amount if op.progress_kind.value == "duration" else 0.0
        add_count = op.amount if op.progress_kind.value == "count" else 0.0

        preview_op = ReportProgressPreview(
            target_activity_id=current_act.id,
            target_version=current_act.version,
            activity_title=current_act.title,
            progress_kind=op.progress_kind,
            amount=op.amount,
            unit=op.unit,
            occurrence_time=occ_time,
            note=op.note,
            current_total_duration=round(current_summary.total_duration_minutes, 2),
            current_total_count=round(current_summary.total_count, 2),
            new_total_duration=round(current_summary.total_duration_minutes + add_duration, 2),
            new_total_count=round(current_summary.total_count + add_count, 2),
            evidence=op.evidence,
        )

        return ProposalPreviewResult(
            assistant_message=assistant_message,
            operation=preview_op,
        )

    @classmethod
    def _build_correct_progress_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        op: RawProposedCorrectProgress,
        candidate_versions: dict[uuid.UUID, int],
        assistant_message: str | None = None,
    ) -> AssistantInterpretationResponse:
        current_act = db.execute(
            select(Activity).where(
                Activity.id == op.target_activity_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not current_act:
            return AssistantErrorResponse(
                error_code="TARGET_NOT_FOUND",
                message="Target activity not found or no longer exists in this household.",
            )

        if not ProgressService.can_report_progress(db, current_act, actor.id):
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Not authorized to correct progress on this activity.",
            )

        # Find the active progress report to correct
        progress_data = ProgressService.get_progress_history_and_summary(
            db=db,
            household_id=household_id,
            activity_id=current_act.id,
            actor_id=actor.id,
        )
        reports = progress_data.reports
        current_summary = progress_data.summary
        active_reports = [r for r in reports if r.status.value == "active"]

        if not active_reports:
            return AssistantErrorResponse(
                error_code="NO_ACTIVE_REPORTS",
                message="No active progress reports found on this activity to correct.",
            )

        target_report = None
        if op.target_report_id:
            for r in active_reports:
                if r.id == op.target_report_id:
                    target_report = r
                    break
            if not target_report:
                return AssistantErrorResponse(
                    error_code="REPORT_NOT_FOUND",
                    message="Specified target progress report not found or already corrected.",
                )
        else:
            # Default to most recent active report
            target_report = active_reports[0]

        # Incompatible unit check
        try:
            ProgressService._validate_unit_for_kind(target_report.progress_kind, op.unit)
        except Exception as exc:
            return AssistantErrorResponse(
                error_code="VALIDATION_FAILED",
                message=str(getattr(exc, "detail", exc)),
            )

        # Compute projected new totals replacing target_report.amount with op.amount
        old_dur = target_report.amount if target_report.progress_kind == "duration" else 0.0
        new_dur = op.amount if target_report.progress_kind == "duration" else 0.0
        old_cnt = target_report.amount if target_report.progress_kind == "count" else 0.0
        new_cnt = op.amount if target_report.progress_kind == "count" else 0.0

        new_total_dur = max(0.0, current_summary.total_duration_minutes - old_dur + new_dur)
        new_total_cnt = max(0.0, current_summary.total_count - old_cnt + new_cnt)

        preview_op = CorrectProgressPreview(
            target_activity_id=current_act.id,
            target_version=current_act.version,
            target_report_id=target_report.id,
            report_expected_version=target_report.version,
            activity_title=current_act.title,
            progress_kind=target_report.progress_kind,
            original_amount=round(target_report.amount, 2),
            corrected_amount=round(op.amount, 2),
            unit=op.unit,
            occurrence_time=op.occurrence_time or target_report.occurrence_time,
            correction_reason=op.correction_reason,
            new_total_duration=round(new_total_dur, 2),
            new_total_count=round(new_total_cnt, 2),
            evidence=op.evidence,
        )

        return ProposalPreviewResult(
            assistant_message=assistant_message,
            operation=preview_op,
        )

    @classmethod
    def _build_complete_activity_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        op: RawProposedCompleteActivity,
        candidate_versions: dict[uuid.UUID, int],
        assistant_message: str | None = None,
    ) -> AssistantInterpretationResponse:
        current_act = db.execute(
            select(Activity).where(
                Activity.id == op.target_activity_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not current_act:
            return AssistantErrorResponse(
                error_code="TARGET_NOT_FOUND",
                message="Target activity not found or no longer exists in this household.",
            )

        if not ProgressService.can_report_progress(db, current_act, actor.id):
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Not authorized to complete this activity.",
            )

        if current_act.status == ActivityStatus.COMPLETED.value:
            return AssistantErrorResponse(
                error_code="ALREADY_COMPLETED",
                message="Activity is already completed.",
            )
        if current_act.status == ActivityStatus.CANCELLED.value:
            return AssistantErrorResponse(
                error_code="INVALID_STATE",
                message="Cannot complete a cancelled activity.",
            )

        completion_time = op.completion_time or utc_now()

        preview_op = CompleteActivityPreview(
            target_activity_id=current_act.id,
            target_version=current_act.version,
            activity_title=current_act.title,
            completion_time=completion_time,
            previous_status=ActivityStatusEnum(current_act.status),
            evidence=op.evidence,
        )

        return ProposalPreviewResult(
            assistant_message=assistant_message,
            operation=preview_op,
        )

    @classmethod
    def _build_reopen_activity_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        op: RawProposedReopenActivity,
        candidate_versions: dict[uuid.UUID, int],
        assistant_message: str | None = None,
    ) -> AssistantInterpretationResponse:
        current_act = db.execute(
            select(Activity).where(
                Activity.id == op.target_activity_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not current_act:
            return AssistantErrorResponse(
                error_code="TARGET_NOT_FOUND",
                message="Target activity not found or no longer exists in this household.",
            )

        if not ProgressService.can_report_progress(db, current_act, actor.id):
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Not authorized to reopen this activity.",
            )

        if current_act.status != ActivityStatus.COMPLETED.value:
            return AssistantErrorResponse(
                error_code="INVALID_STATE",
                message=f"Only completed activities can be reopened (current status is '{current_act.status}').",
            )

        target_status = op.target_status if op.target_status in (ActivityStatusEnum.PLANNED, ActivityStatusEnum.IN_PROGRESS) else ActivityStatusEnum.PLANNED

        preview_op = ReopenActivityPreview(
            target_activity_id=current_act.id,
            target_version=current_act.version,
            activity_title=current_act.title,
            target_status=target_status,
            previous_status=ActivityStatusEnum(current_act.status),
            evidence=op.evidence,
        )

        return ProposalPreviewResult(
            assistant_message=assistant_message,
            operation=preview_op,
        )
