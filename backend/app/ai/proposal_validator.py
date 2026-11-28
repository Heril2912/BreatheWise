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

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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
    CancelActivityPreview,
    CompleteActivityPreview,
    CorrectProgressPreview,
    CreateActivityPreview,
    ProposalPreviewResult,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCancelActivity,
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


_CREATE_VERB_RE = re.compile(
    r"\b(?:add|create|new|schedule\s+(?:a\s+new|another)|book\s+(?:a\s+new|another))\b",
    re.IGNORECASE,
)
_UPDATE_VERB_RE = re.compile(
    r"\b(?:update|change|move|reschedule|edit|rename|shift|postpone|delay)\b",
    re.IGNORECASE,
)
_CANCEL_OR_SET_RE = re.compile(
    r"\b(?:cancel|delete|remove|set)\b",
    re.IGNORECASE,
)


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
        *,
        user_text: str | None = None,
        timezone: str = "UTC",
        bound_candidate_ids: set[uuid.UUID] | None = None,
        is_clarification_reply: bool = False,
        current_focus_id: uuid.UUID | None = None,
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
                assistant_message=outcome.assistant_message,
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

            # Guard 1: Enforce create vs update semantic consistency on fresh turns
            if user_text and not is_clarification_reply:
                intent_clarify = cls._check_create_update_intent_mismatch(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    raw_op=raw_op,
                    user_text=user_text,
                    timezone=timezone,
                )
                if intent_clarify is not None:
                    return intent_clarify

            # Guard 2: Enforce backend-owned target disambiguation before proposal creation
            target_id = getattr(raw_op, "target_activity_id", None)
            if target_id is not None and user_text is not None:
                ambiguity_clarify = cls._check_target_ambiguity(
                    db=db,
                    household_id=household_id,
                    actor=actor,
                    raw_op=raw_op,
                    target_id=target_id,
                    user_text=user_text,
                    timezone=timezone,
                    bound_candidate_ids=bound_candidate_ids,
                    is_clarification_reply=is_clarification_reply,
                    current_focus_id=current_focus_id,
                )
                if ambiguity_clarify is not None:
                    return ambiguity_clarify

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
                    user_text=user_text,
                    timezone=timezone,
                )

            elif isinstance(raw_op, RawProposedCancelActivity):
                return cls._build_cancel_activity_preview(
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
        user_text: str | None = None,
        timezone: str = "UTC",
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

        # Semantic consistency check: destination time requested in user_text vs proposed scheduled_start
        if user_text and op.status != ActivityStatusEnum.CANCELLED:
            time_clarify = cls._check_requested_destination_time_consistency(
                user_text=user_text,
                op=op,
                current_act=current_act,
                timezone=timezone,
            )
            if time_clarify is not None:
                return time_clarify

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

        _GENERIC_QUERY_TOKENS = {
            "a", "an", "the", "my", "our", "all", "everything", "anything",
            "activity", "activities", "schedule", "scheduled", "plan", "plans",
            "planned", "task", "tasks", "event", "events", "today", "tomorrow",
            "yesterday", "tonight", "day", "week", "month", "upcoming", "for",
            "on", "in", "at", "to", "of", "tell", "me", "which", "what", "whats",
            "is", "are", "show", "list", "get", "find", "check", "do", "i", "have",
            "we", "there", "any",
        }
        raw_q = query_op.query_text.strip() if query_op.query_text else None
        if raw_q:
            q_tokens = [
                tok.strip(".,?!'\"()[]{}:;")
                for tok in raw_q.lower().split()
                if tok.strip(".,?!'\"()[]{}:;")
            ]
            if q_tokens and all(tok in _GENERIC_QUERY_TOKENS for tok in q_tokens):
                raw_q = None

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

    @classmethod
    def _to_candidate_summary(cls, act: Activity) -> CandidateActivitySummary:
        return CandidateActivitySummary(
            id=act.id,
            version=act.version,
            title=act.title,
            status=ActivityStatusEnum(act.status),
            scheduled_date=act.scheduled_date,
            scheduled_start=act.scheduled_start,
            subject_type=SubjectTypeEnum(act.subject_type),
        )

    @classmethod
    def _check_create_update_intent_mismatch(
        cls,
        *,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        raw_op: RawProposedOperation,
        user_text: str,
        timezone: str,
    ) -> AssistantClarifyResponse | None:
        has_create = bool(_CREATE_VERB_RE.search(user_text))
        has_update = bool(_UPDATE_VERB_RE.search(user_text))
        has_cancel_or_set = bool(_CANCEL_OR_SET_RE.search(user_text))

        # Explicit create ("add ...") must not silently overwrite an existing record
        if (
            isinstance(raw_op, RawProposedUpdateActivity)
            and raw_op.status != ActivityStatusEnum.CANCELLED
            and has_create
            and not has_update
            and not has_cancel_or_set
        ):
            act = db.execute(
                select(Activity).where(
                    Activity.id == raw_op.target_activity_id,
                    Activity.household_id == household_id,
                )
            ).scalar_one_or_none()
            cands = (
                [cls._to_candidate_summary(act)]
                if act and ActivityService.can_view_activity(db, act, actor.id)
                else []
            )
            title_label = act.title if act else (raw_op.title or "this activity")
            q = (
                f"You already have '{title_label}' scheduled. "
                f"Did you want to add a new '{title_label}' activity or update the existing one?"
            )
            return AssistantClarifyResponse(
                assistant_message=q,
                question=q,
                candidate_activities=cands,
            )

        # Explicit update ("move/reschedule/update/change ...") must not silently create
        if isinstance(raw_op, RawProposedCreateActivity) and has_update and not has_create:
            now_utc = datetime.now(UTC)
            active_acts = (
                db.execute(
                    select(Activity)
                    .where(
                        Activity.household_id == household_id,
                        Activity.status.in_(
                            [ActivityStatus.PLANNED.value, ActivityStatus.IN_PROGRESS.value]
                        ),
                        (Activity.purge_eligible_at.is_(None))
                        | (Activity.purge_eligible_at > now_utc),
                    )
                    .order_by(Activity.scheduled_start.asc().nullslast(), Activity.created_at.asc())
                )
                .scalars()
                .all()
            )
            norm_title = " ".join((raw_op.title or "").lower().split())
            permitted = [
                a
                for a in active_acts
                if ActivityService.can_view_activity(db, a, actor.id)
                and (not norm_title or norm_title in " ".join(a.title.lower().split()))
            ][:10]
            q = (
                f"Which existing '{raw_op.title}' activity did you want to update?"
                if permitted
                else f"I couldn't find an existing '{raw_op.title}' activity to update. Did you want to add a new one instead?"
            )
            return AssistantClarifyResponse(
                assistant_message=q,
                question=q,
                candidate_activities=[cls._to_candidate_summary(a) for a in permitted],
            )

        return None

    @classmethod
    def _check_target_ambiguity(
        cls,
        *,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        raw_op: RawProposedOperation,
        target_id: uuid.UUID,
        user_text: str,
        timezone: str,
        bound_candidate_ids: set[uuid.UUID] | None,
        is_clarification_reply: bool,
        current_focus_id: uuid.UUID | None,
    ) -> AssistantClarifyResponse | None:
        try:
            tz = ZoneInfo(timezone or "UTC")
        except (ZoneInfoNotFoundError, ValueError):
            tz = ZoneInfo("UTC")

        now_utc = datetime.now(UTC)
        target_act = db.execute(
            select(Activity).where(
                Activity.id == target_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()
        if not target_act or not ActivityService.can_view_activity(db, target_act, actor.id):
            return None

        # Determine relevant lifecycle statuses for the requested operation
        if isinstance(raw_op, RawProposedReopenActivity):
            allowed_statuses = [ActivityStatus.COMPLETED.value]
        else:
            allowed_statuses = [
                ActivityStatus.PLANNED.value,
                ActivityStatus.IN_PROGRESS.value,
            ]

        # If responding to a bound clarification, scope strictly to permitted active bound candidates
        if is_clarification_reply and bound_candidate_ids:
            bound_acts = (
                db.execute(
                    select(Activity)
                    .where(
                        Activity.household_id == household_id,
                        Activity.id.in_(list(bound_candidate_ids)),
                        Activity.status.in_(allowed_statuses),
                        (Activity.purge_eligible_at.is_(None))
                        | (Activity.purge_eligible_at > now_utc),
                    )
                    .order_by(Activity.scheduled_start.asc().nullslast(), Activity.created_at.asc())
                )
                .scalars()
                .all()
            )
            candidates = [
                a for a in bound_acts if ActivityService.can_view_activity(db, a, actor.id)
            ]
            if candidates and target_id not in {a.id for a in candidates}:
                return cls._format_ambiguity_clarification(candidates, tz)
        else:
            same_title_acts = (
                db.execute(
                    select(Activity)
                    .where(
                        Activity.household_id == household_id,
                        Activity.title.ilike(target_act.title),
                        Activity.status.in_(allowed_statuses),
                        (Activity.purge_eligible_at.is_(None))
                        | (Activity.purge_eligible_at > now_utc),
                    )
                    .order_by(Activity.scheduled_start.asc().nullslast(), Activity.created_at.asc())
                )
                .scalars()
                .all()
            )
            candidates = [
                a for a in same_title_acts if ActivityService.can_view_activity(db, a, actor.id)
            ]

        if len(candidates) <= 1:
            return None

        text_lower = user_text.lower()
        # Explicit UUID selection resolves unambiguously
        if str(target_id).lower() in text_lower:
            return None

        # Explicit conversational pronoun reference to valid focus when title is NOT repeated
        title_lower = " ".join(target_act.title.lower().split())
        if (
            not is_clarification_reply
            and current_focus_id == target_id
            and title_lower not in text_lower
            and re.search(r"\b(?:it|this|that|this one|that one)\b", text_lower)
        ):
            return None

        # Check distinguishing date/time tokens across all permitted candidates
        def _tokens_for(act: Activity) -> tuple[set[str], set[str]]:
            time_toks: set[str] = set()
            date_toks: set[str] = set()
            local_day: date | None = None
            if act.scheduled_start is not None:
                local_dt = (
                    act.scheduled_start.replace(tzinfo=UTC).astimezone(tz)
                    if act.scheduled_start.tzinfo is None
                    else act.scheduled_start.astimezone(tz)
                )
                local_day = local_dt.date()
                h12 = local_dt.hour % 12 or 12
                ampm = "am" if local_dt.hour < 12 else "pm"
                time_toks.update(
                    {
                        f"{h12} {ampm}",
                        f"{h12}{ampm}",
                        f"{h12}:{local_dt.minute:02d} {ampm}",
                        f"{h12}:{local_dt.minute:02d}{ampm}",
                        f"{local_dt.hour:02d}:{local_dt.minute:02d}",
                    }
                )
                if local_dt.minute == 0:
                    time_toks.add(f"{h12}:00")
            elif act.scheduled_date is not None:
                local_day = act.scheduled_date

            if local_day is not None:
                date_toks.update(
                    {
                        local_day.isoformat(),
                        local_day.strftime("%b %d").lower(),
                        local_day.strftime("%B %d").lower(),
                        local_day.strftime("%A").lower(),
                    }
                )
            return date_toks, time_toks

        target_dates, target_times = _tokens_for(target_act)
        other_dates: set[str] = set()
        other_times: set[str] = set()
        for other in candidates:
            if other.id != target_act.id:
                od, ot = _tokens_for(other)
                other_dates.update(od)
                other_times.update(ot)

        unique_times = target_times - other_times
        unique_dates = target_dates - other_dates
        has_unique_time = any(tok in text_lower for tok in unique_times)
        has_unique_date = any(tok in text_lower for tok in unique_dates)

        if has_unique_time or has_unique_date:
            return None

        return cls._format_ambiguity_clarification(candidates, tz)

    @classmethod
    def _format_ambiguity_clarification(
        cls,
        candidates: list[Activity],
        tz: ZoneInfo,
    ) -> AssistantClarifyResponse:
        options: list[str] = []
        for idx, act in enumerate(candidates, start=1):
            if act.scheduled_start is not None:
                local_dt = (
                    act.scheduled_start.replace(tzinfo=UTC).astimezone(tz)
                    if act.scheduled_start.tzinfo is None
                    else act.scheduled_start.astimezone(tz)
                )
                when = local_dt.strftime("%b %d at %I:%M %p")
            elif act.scheduled_date is not None:
                when = act.scheduled_date.strftime("%b %d")
            else:
                when = "unscheduled"
            options.append(f"{idx}) {act.title} ({when})")
        title_label = candidates[0].title if candidates else "activity"
        question = (
            f"I found {len(candidates)} matching '{title_label}' activities: "
            + "; ".join(options)
            + ". Which one did you mean?"
        )
        return AssistantClarifyResponse(
            assistant_message=question,
            question=question,
            candidate_activities=[cls._to_candidate_summary(a) for a in candidates],
        )

    @classmethod
    def _check_requested_destination_time_consistency(
        cls,
        *,
        user_text: str,
        op: RawProposedUpdateActivity,
        current_act: Activity,
        timezone: str,
    ) -> AssistantClarifyResponse | None:
        """
        Verify that an unambiguous requested destination time (e.g., "move the 9 am X to 10 am")
        matches the proposed scheduled_start in the user's timezone. Never inspects model reason/note.
        """
        to_matches = list(
            re.finditer(
                r"\b(?:to|->)\s*(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b",
                user_text,
                re.IGNORECASE,
            )
        )
        chosen_match = to_matches[-1] if to_matches else None

        if chosen_match is None and _UPDATE_VERB_RE.search(user_text):
            stripped = re.sub(
                r"\b(?:the|from)\s+\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?\b",
                " ",
                user_text,
                flags=re.IGNORECASE,
            )
            alt_matches = list(
                re.finditer(
                    r"\b(?:at|for)\s*(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?\b",
                    stripped,
                    re.IGNORECASE,
                )
            )
            if alt_matches:
                chosen_match = alt_matches[-1]

        if chosen_match is None:
            return None

        raw_h = int(chosen_match.group(1))
        raw_m = int(chosen_match.group(2)) if chosen_match.group(2) is not None else 0
        raw_ampm = (chosen_match.group(3) or "").replace(".", "").lower()

        if raw_m >= 60 or raw_h > 23:
            return None

        # Ambiguous bare 1-12 number without AM/PM and without 24h context
        if not raw_ampm and chosen_match.group(2) is None and 1 <= raw_h <= 12:
            q = f"Did you mean {raw_h}:00 AM or {raw_h}:00 PM for '{current_act.title}'?"
            return AssistantClarifyResponse(
                assistant_message=q,
                question=q,
                candidate_activities=[cls._to_candidate_summary(current_act)],
            )

        if raw_ampm == "am":
            dest_h = 0 if raw_h == 12 else raw_h
        elif raw_ampm == "pm":
            dest_h = 12 if raw_h == 12 else raw_h + 12
        else:
            dest_h = raw_h

        if dest_h > 23:
            return None

        try:
            tz = ZoneInfo(timezone or "UTC")
        except (ZoneInfoNotFoundError, ValueError):
            tz = ZoneInfo("UTC")

        matches_proposed = False
        if op.scheduled_start is not None:
            local_dt = (
                op.scheduled_start.replace(tzinfo=tz)
                if op.scheduled_start.tzinfo is None
                else op.scheduled_start.astimezone(tz)
            )
            matches_proposed = (local_dt.hour, local_dt.minute) == (dest_h, raw_m)

        if matches_proposed:
            return None

        h12 = dest_h % 12 or 12
        ampm_label = "AM" if dest_h < 12 else "PM"
        dest_label = f"{h12}:{raw_m:02d} {ampm_label}"
        q = (
            f"You asked to move '{current_act.title}' to {dest_label}, "
            f"which didn't match the proposed schedule. Should I reschedule '{current_act.title}' to {dest_label}?"
        )
        return AssistantClarifyResponse(
            assistant_message=q,
            question=q,
            candidate_activities=[cls._to_candidate_summary(current_act)],
        )

    @classmethod
    def _build_cancel_activity_preview(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        op: RawProposedCancelActivity,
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

        if not ActivityService.can_view_activity(db, current_act, actor.id):
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Target activity is not accessible.",
            )

        if current_act.subject_type == SubjectType.ADULT.value and current_act.subject_user_id != actor.id:
            return AssistantErrorResponse(
                error_code="PERMISSION_DENIED",
                message="Cannot cancel another adult's activity.",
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
                    message="Only active guardians may cancel a child's activity.",
                )

        if op.target_activity_id in candidate_versions:
            initial_version = candidate_versions[op.target_activity_id]
            if current_act.version != initial_version:
                return AssistantErrorResponse(
                    error_code="STALE_CONTEXT",
                    message=f"Target activity was modified during interpretation (current version {current_act.version} != expected {initial_version}). Please re-evaluate.",
                )

        if current_act.status == ActivityStatus.CANCELLED.value:
            return AssistantErrorResponse(
                error_code="INVALID_STATE",
                message="Activity is already cancelled.",
            )

        preview_op = CancelActivityPreview(
            target_activity_id=current_act.id,
            target_version=current_act.version,
            activity_title=current_act.title,
            previous_status=ActivityStatusEnum(current_act.status),
            reason=op.reason,
            evidence=op.evidence,
        )

        return ProposalPreviewResult(
            assistant_message=assistant_message,
            operation=preview_op,
        )
