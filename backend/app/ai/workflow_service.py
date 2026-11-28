"""
Assistant Workflow and Proposal Persistence Service (Phase 2C.1).

Responsibilities:
- Stores validated proposals as pending proposals with configurable TTL.
- Stores pending clarification questions and handles bounded multi-turn replies.
- Enforces strict actor and household scoping.
- Enforces workflow optimistic concurrency via revisions (rejecting stale updates).
- Explicit expiry evaluation: expired proposals/clarifications are marked EXPIRED and never returned as actionable.
- Maintenance cleanup function to purge expired/superseded records beyond retention window.
- ZERO activity database mutations.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.ai.models import (
    AssistantClarification,
    AssistantClarificationState,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
    utc_now,
)
from app.ai.environmental_evaluator import EnvironmentalEvaluationResult
from app.ai.schemas import (
    ActivityContext,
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
    InterpretationContextEnvelope,
    ProposalApplyResponse,
    ProposalRejectResponse,
    ReopenActivityPreview,
    ReportProgressPreview,
    UpdateActivityPreview,
    ValidatedPreviewOperation,
)
from app.core.config import settings
from app.modules.identity.models import User
from app.modules.planner.models import Activity, ActivityProgressReport, ActivityStatus, ProgressStatus
from app.modules.planner.schemas import (
    ActivityCompleteRequest,
    ActivityReopenRequest,
    ActivityStatusEnum,
    ManualCreateActivityRequest,
    ManualUpdateActivityRequest,
    ProgressCorrectionRequest,
    ProgressKindEnum,
    ProgressReportRequest,
    ProgressUnitEnum,
    SubjectTypeEnum,
)
from app.modules.planner.service import ActivityService
from app.modules.planner.progress_service import ProgressService

logger = logging.getLogger(__name__)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def resolve_local_to_utc(dt: datetime | None, tz_name: str) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            tz = ZoneInfo(tz_name or "UTC")
        except ZoneInfoNotFoundError:
            tz = UTC
        return dt.replace(tzinfo=tz).astimezone(UTC)
    return dt.astimezone(UTC)


class WorkflowService:
    @classmethod
    def enforce_expiry_on_workflow(
        cls, db: Session, workflow: AssistantWorkflow, now: datetime | None = None
    ) -> bool:
        """
        Evaluates workflow expiration. If expired, updates its status and its child
        proposals/clarifications to EXPIRED. Returns True if expired, False if still active.
        """
        current_time = ensure_utc(now) or utc_now()
        if workflow.status in (
            AssistantWorkflowState.SUPERSEDED.value,
            AssistantWorkflowState.APPLIED.value,
            AssistantWorkflowState.REJECTED.value,
        ):
            return False

        wf_expires = ensure_utc(workflow.expires_at)
        if wf_expires and wf_expires <= current_time:
            if workflow.status != AssistantWorkflowState.EXPIRED.value:
                workflow.status = AssistantWorkflowState.EXPIRED.value
                workflow.updated_at = current_time

                # Expire any pending proposals
                db.execute(
                    update(AssistantProposal)
                    .where(
                        AssistantProposal.workflow_id == workflow.id,
                        AssistantProposal.status == AssistantProposalState.PENDING.value,
                    )
                    .values(
                        status=AssistantProposalState.EXPIRED.value,
                        updated_at=current_time,
                    )
                )

                # Expire any pending clarifications
                db.execute(
                    update(AssistantClarification)
                    .where(
                        AssistantClarification.workflow_id == workflow.id,
                        AssistantClarification.status == AssistantClarificationState.PENDING.value,
                    )
                    .values(status=AssistantClarificationState.EXPIRED.value)
                )
                db.flush()
            return True

        return False

    @classmethod
    def supersede_active_workflows_for_actor(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        except_workflow_id: uuid.UUID | None = None,
    ) -> None:
        """
        Marks any active pending workflows for this actor in this household as SUPERSEDED
        when a new explicit request arrives.
        """
        now = utc_now()
        stmt = (
            update(AssistantWorkflow)
            .where(
                AssistantWorkflow.household_id == household_id,
                AssistantWorkflow.actor_user_id == actor_id,
                AssistantWorkflow.status.in_([
                    AssistantWorkflowState.PENDING_PROPOSAL.value,
                    AssistantWorkflowState.PENDING_CLARIFICATION.value,
                ]),
            )
        )
        if except_workflow_id:
            stmt = stmt.where(AssistantWorkflow.id != except_workflow_id)

        stmt = stmt.values(
            status=AssistantWorkflowState.SUPERSEDED.value,
            updated_at=now,
        )
        db.execute(stmt)

        # Also supersede their pending proposals
        prop_stmt = (
            update(AssistantProposal)
            .where(
                AssistantProposal.household_id == household_id,
                AssistantProposal.actor_user_id == actor_id,
                AssistantProposal.status == AssistantProposalState.PENDING.value,
            )
        )
        if except_workflow_id:
            prop_stmt = prop_stmt.where(AssistantProposal.workflow_id != except_workflow_id)

        prop_stmt = prop_stmt.values(
            status=AssistantProposalState.SUPERSEDED.value,
            updated_at=now,
        )
        db.execute(prop_stmt)

        # Also supersede pending clarifications
        clar_stmt = (
            update(AssistantClarification)
            .where(
                AssistantClarification.status == AssistantClarificationState.PENDING.value,
                AssistantClarification.workflow_id.in_(
                    select(AssistantWorkflow.id).where(
                        AssistantWorkflow.household_id == household_id,
                        AssistantWorkflow.actor_user_id == actor_id,
                        AssistantWorkflow.status == AssistantWorkflowState.SUPERSEDED.value,
                    )
                ),
            )
            .values(status=AssistantClarificationState.SUPERSEDED.value)
        )
        db.execute(clar_stmt)
        db.flush()

    @classmethod
    def persist_proposal(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        initial_text: str,
        timezone: str,
        reference_timestamp: datetime,
        operation: ValidatedPreviewOperation,
        submission_key: str | None = None,
        workflow_id: uuid.UUID | None = None,
        expected_revision: int | None = None,
        assistant_message: str | None = None,
        environmental_review: EnvironmentalEvaluationResult | None = None,
        activity_context: ActivityContext | None = None,
    ) -> AssistantProposeResponse:
        """
        Persists a pending proposal in the database.
        If workflow_id is provided, verifies and increments revision.
        Otherwise creates a new workflow.
        """
        now = utc_now()
        proposal_ttl = timedelta(seconds=settings.ASSISTANT_PROPOSAL_EXPIRY_SECONDS)
        expires_at = now + proposal_ttl

        if workflow_id:
            wf = db.get(AssistantWorkflow, workflow_id)
            if not wf or wf.household_id != household_id or wf.actor_user_id != actor.id:
                raise ValueError("Workflow not found or access denied.")
            
            if expected_revision is not None and wf.revision != expected_revision:
                raise ValueError(
                    f"Stale workflow revision {expected_revision}; current is {wf.revision}."
                )

            wf.status = AssistantWorkflowState.PENDING_PROPOSAL.value
            wf.revision += 1
            wf.expires_at = expires_at
            wf.updated_at = now
        else:
            # Supersede prior active workflows for this actor
            cls.supersede_active_workflows_for_actor(db, household_id, actor.id)

            wf = AssistantWorkflow(
                household_id=household_id,
                actor_user_id=actor.id,
                status=AssistantWorkflowState.PENDING_PROPOSAL.value,
                revision=1,
                initial_text=initial_text,
                timezone=timezone,
                reference_timestamp=reference_timestamp,
                submission_key=submission_key,
                expires_at=expires_at,
            )
            db.add(wf)
            db.flush()

        # Build proposal record
        target_activity_id = None
        target_version = None
        before_state = None
        proposed_changes: dict[str, Any] = {}
        clear_fields = []
        evidence = []
        raw_time_expression = operation.raw_time_expression

        if isinstance(operation, CreateActivityPreview):
            op_name = "create_activity"
            proposed_changes = {
                "title": operation.title,
                "description": operation.description,
                "location": operation.location,
                "subject_type": operation.subject_type.value,
                "subject_user_id": str(operation.subject_user_id) if operation.subject_user_id else None,
                "subject_child_id": str(operation.subject_child_id) if operation.subject_child_id else None,
                "scheduled_date": operation.scheduled_date.isoformat() if operation.scheduled_date else None,
                "scheduled_start": (
                    resolve_local_to_utc(operation.scheduled_start, timezone).isoformat()
                    if operation.scheduled_start
                    else None
                ),
                "scheduled_end": (
                    resolve_local_to_utc(operation.scheduled_end, timezone).isoformat()
                    if operation.scheduled_end
                    else None
                ),
            }
            evidence = [ev.model_dump() for ev in operation.evidence]
        elif isinstance(operation, UpdateActivityPreview):
            op_name = "update_activity"
            target_activity_id = operation.target_activity_id
            target_version = operation.target_version
            before_state = operation.before_state
            proposed_changes = operation.proposed_changes
            clear_fields = operation.clear_fields
            evidence = [ev.model_dump() for ev in operation.evidence]
        elif isinstance(operation, ReportProgressPreview):
            op_name = "report_progress"
            target_activity_id = operation.target_activity_id
            target_version = operation.target_version
            before_state = {
                "activity_title": operation.activity_title,
                "current_total_duration": operation.current_total_duration,
                "current_total_count": operation.current_total_count,
            }
            proposed_changes = {
                "progress_kind": operation.progress_kind.value,
                "amount": operation.amount,
                "unit": operation.unit.value,
                "occurrence_time": operation.occurrence_time.isoformat(),
                "note": operation.note,
                "new_total_duration": operation.new_total_duration,
                "new_total_count": operation.new_total_count,
            }
            evidence = [ev.model_dump() for ev in operation.evidence]
        elif isinstance(operation, CorrectProgressPreview):
            op_name = "correct_progress"
            target_activity_id = operation.target_activity_id
            target_version = operation.target_version
            before_state = {
                "activity_title": operation.activity_title,
                "target_report_id": str(operation.target_report_id),
                "original_amount": operation.original_amount,
                "report_expected_version": operation.report_expected_version,
            }
            proposed_changes = {
                "target_report_id": str(operation.target_report_id),
                "report_expected_version": operation.report_expected_version,
                "progress_kind": operation.progress_kind.value,
                "amount": operation.corrected_amount,
                "unit": operation.unit.value,
                "occurrence_time": operation.occurrence_time.isoformat(),
                "correction_reason": operation.correction_reason,
                "new_total_duration": operation.new_total_duration,
                "new_total_count": operation.new_total_count,
            }
            evidence = [ev.model_dump() for ev in operation.evidence]
        elif isinstance(operation, CompleteActivityPreview):
            op_name = "complete_activity"
            target_activity_id = operation.target_activity_id
            target_version = operation.target_version
            before_state = {
                "activity_title": operation.activity_title,
                "previous_status": operation.previous_status.value,
            }
            proposed_changes = {
                "completion_time": operation.completion_time.isoformat(),
            }
            evidence = [ev.model_dump() for ev in operation.evidence]
        elif isinstance(operation, ReopenActivityPreview):
            op_name = "reopen_activity"
            target_activity_id = operation.target_activity_id
            target_version = operation.target_version
            before_state = {
                "activity_title": operation.activity_title,
                "previous_status": operation.previous_status.value,
            }
            proposed_changes = {
                "target_status": operation.target_status.value,
            }
            evidence = [ev.model_dump() for ev in operation.evidence]
        elif isinstance(operation, CancelActivityPreview):
            op_name = "cancel_activity"
            target_activity_id = operation.target_activity_id
            target_version = operation.target_version
            before_state = {
                "activity_title": operation.activity_title,
                "previous_status": operation.previous_status.value,
            }
            proposed_changes = {
                "status": "cancelled",
                "reason": operation.reason,
            }
            clear_fields = []
            evidence = [ev.model_dump() for ev in operation.evidence]
        else:
            raise ValueError(f"Unsupported preview operation type {type(operation)}")

        if environmental_review is not None:
            proposed_changes["_environmental_review"] = environmental_review.model_dump(mode="json")
        if activity_context is not None:
            proposed_changes["_activity_context"] = activity_context.model_dump(mode="json")

        proposal = AssistantProposal(
            workflow_id=wf.id,
            household_id=household_id,
            actor_user_id=actor.id,
            status=AssistantProposalState.PENDING.value,
            operation=op_name,
            target_activity_id=target_activity_id,
            target_version=target_version,
            before_state=before_state,
            proposed_changes=proposed_changes,
            clear_fields=clear_fields,
            evidence=evidence,
            raw_time_expression=raw_time_expression,
            expires_at=expires_at,
        )
        db.add(proposal)
        db.flush()

        return AssistantProposeResponse(
            workflow_id=wf.id,
            workflow_revision=wf.revision,
            proposal_id=proposal.id,
            household_id=household_id,
            actor_user_id=actor.id,
            status="pending_review",
            review_required=True,
            operation=operation,
            expires_at=expires_at,
            assistant_message=assistant_message,
            environmental_review=environmental_review,
            notice="This is a pending proposal awaiting user review. No activity changes have been saved.",
        )

    @classmethod
    def persist_clarification(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        initial_text: str,
        timezone: str,
        reference_timestamp: datetime,
        question: str,
        candidate_activities: list[CandidateActivitySummary],
        submission_key: str | None = None,
        workflow_id: uuid.UUID | None = None,
        expected_revision: int | None = None,
        assistant_message: str | None = None,
    ) -> AssistantClarifyResponse:
        """
        Persists a pending clarification question in the database.
        """
        now = utc_now()
        clar_ttl = timedelta(seconds=settings.ASSISTANT_CLARIFICATION_EXPIRY_SECONDS)
        expires_at = now + clar_ttl

        if workflow_id:
            wf = db.get(AssistantWorkflow, workflow_id)
            if not wf or wf.household_id != household_id or wf.actor_user_id != actor.id:
                raise ValueError("Workflow not found or access denied.")
            if expected_revision is not None and wf.revision != expected_revision:
                raise ValueError(
                    f"Stale workflow revision {expected_revision}; current is {wf.revision}."
                )
            wf.status = AssistantWorkflowState.PENDING_CLARIFICATION.value
            wf.revision += 1
            wf.expires_at = expires_at
            wf.updated_at = now

            # Determine turn number
            max_turn = db.scalar(
                select(func.coalesce(func.max(AssistantClarification.turn_number), 0)).where(
                    AssistantClarification.workflow_id == wf.id
                )
            )
            turn_number = (max_turn or 0) + 1
        else:
            cls.supersede_active_workflows_for_actor(db, household_id, actor.id)

            wf = AssistantWorkflow(
                household_id=household_id,
                actor_user_id=actor.id,
                status=AssistantWorkflowState.PENDING_CLARIFICATION.value,
                revision=1,
                initial_text=initial_text,
                timezone=timezone,
                reference_timestamp=reference_timestamp,
                submission_key=submission_key,
                expires_at=expires_at,
            )
            db.add(wf)
            db.flush()
            turn_number = 1

        cand_ids = [str(c.id) for c in candidate_activities]
        clar = AssistantClarification(
            workflow_id=wf.id,
            turn_number=turn_number,
            question=question,
            candidate_activity_ids=cand_ids,
            status=AssistantClarificationState.PENDING.value,
            expires_at=expires_at,
        )
        db.add(clar)
        db.flush()

        return AssistantClarifyResponse(
            workflow_id=wf.id,
            workflow_revision=wf.revision,
            clarification_id=clar.id,
            turn_number=turn_number,
            question=question,
            candidate_activities=candidate_activities,
            expires_at=expires_at,
            assistant_message=assistant_message or question,
        )

    @classmethod
    def get_workflow_and_proposal(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        workflow_id: uuid.UUID,
    ) -> tuple[AssistantWorkflow, AssistantProposal | None, AssistantClarification | None]:
        """
        Retrieves a workflow and its active proposal or clarification, enforcing membership,
        actor matching, and expiration.
        """
        ActivityService.verify_active_membership(db, household_id, actor_id)

        wf = db.get(AssistantWorkflow, workflow_id)
        if not wf or wf.household_id != household_id or wf.actor_user_id != actor_id:
            raise ValueError("Workflow not found or access denied.")

        cls.enforce_expiry_on_workflow(db, wf)

        active_prop = db.execute(
            select(AssistantProposal)
            .where(
                AssistantProposal.workflow_id == wf.id,
                AssistantProposal.status == AssistantProposalState.PENDING.value,
            )
            .order_by(AssistantProposal.created_at.desc())
        ).scalars().first()

        active_clar = db.execute(
            select(AssistantClarification)
            .where(
                AssistantClarification.workflow_id == wf.id,
                AssistantClarification.status == AssistantClarificationState.PENDING.value,
            )
            .order_by(AssistantClarification.turn_number.desc())
        ).scalars().first()

        return wf, active_prop, active_clar

    @classmethod
    def purge_expired_records(cls, db: Session, retention_seconds: int | None = None) -> int:
        """
        Deletes expired or superseded workflows and their proposals/clarifications that are
        older than retention_seconds. Preserves active, pending, or recent records.
        """
        cutoff_seconds = retention_seconds or settings.ASSISTANT_RETENTION_PURGE_SECONDS
        cutoff = utc_now() - timedelta(seconds=cutoff_seconds)

        # For SQLite and Postgres compatibility, compare against cutoff
        terminal_statuses = [
            AssistantWorkflowState.EXPIRED.value,
            AssistantWorkflowState.SUPERSEDED.value,
            AssistantWorkflowState.APPLIED.value,
            AssistantWorkflowState.REJECTED.value,
        ]

        stmt = select(AssistantWorkflow).where(
            AssistantWorkflow.status.in_(terminal_statuses),
        )
        wfs = db.execute(stmt).scalars().all()
        to_delete = [w for w in wfs if ensure_utc(w.updated_at) and ensure_utc(w.updated_at) <= cutoff]
        count = len(to_delete)
        for w in to_delete:
            db.delete(w)
        db.flush()
        return count

    @classmethod
    def apply_proposal(
        cls,
        db: Session,
        household_id: uuid.UUID,
        proposal_id: uuid.UUID,
        actor: User,
        expected_revision: int,
    ) -> ProposalApplyResponse:
        """
        Atomically validates permissions, domain rules, optimistic versions, and applies a proposal.
        Idempotent: if already applied, safely returns the existing application outcome.
        """
        # Verify active household membership
        ActivityService.verify_active_membership(db, household_id, actor.id)

        # 1. Fetch proposal with row-level lock where supported
        prop = db.execute(
            select(AssistantProposal)
            .where(
                AssistantProposal.id == proposal_id,
                AssistantProposal.household_id == household_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not prop:
            raise HTTPException(
                status_code=404, detail="Proposal not found or access denied."
            )

        # Scoping: actor who requested must match actor applying
        if prop.actor_user_id != actor.id:
            raise HTTPException(
                status_code=404, detail="Proposal not found or access denied."
            )

        # 2. Fetch parent workflow
        wf = db.get(AssistantWorkflow, prop.workflow_id)
        if not wf:
            raise HTTPException(
                status_code=404, detail="Workflow not found or access denied."
            )

        # Check revision match
        if wf.revision != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Stale workflow revision. Expected {expected_revision}, but current is {wf.revision}.",
            )

        # 3. Check idempotency: If already applied, replay committed result
        if prop.status == AssistantProposalState.APPLIED.value:
            # Check if associated activity was purged under retention policy
            if not prop.applied_activity_id:
                # Tombstone state: activity was purged under retention policy
                return ProposalApplyResponse(
                    proposal_id=prop.id,
                    workflow_id=wf.id,
                    activity_id=None,
                    is_replayed=True,
                    is_purged=True,
                    applied_at=prop.applied_at or prop.updated_at,
                    message="Proposal was previously applied, but the activity was purged under the 30-day retention policy.",
                )

            applied_act = db.get(Activity, prop.applied_activity_id)
            if not applied_act or (applied_act.purge_eligible_at and ensure_utc(applied_act.purge_eligible_at) <= utc_now()):
                # Activity is gone or has reached its retention deadline
                return ProposalApplyResponse(
                    proposal_id=prop.id,
                    workflow_id=wf.id,
                    activity_id=None,
                    is_replayed=True,
                    is_purged=True,
                    applied_at=prop.applied_at or prop.updated_at,
                    message="Proposal was previously applied, but the activity was purged under the 30-day retention policy.",
                )

            if not ActivityService.can_view_activity(db, applied_act, actor.id):
                raise HTTPException(
                    status_code=404, detail="Associated activity no longer accessible."
                )

            speech_meta = None
            try:
                from app.ai.speech_formatter import SpeechFormatter
                speech_meta = SpeechFormatter.format_apply_outcome(
                    outcome=ProposalApplyResponse(
                        proposal_id=prop.id,
                        workflow_id=wf.id,
                        activity_id=applied_act.id,
                        is_replayed=True,
                        is_purged=False,
                        applied_at=prop.applied_at or prop.updated_at,
                        message="Proposal was already applied. Replaying committed outcome.",
                    ),
                    activity_title=getattr(applied_act, "title", None),
                    operation=prop.operation,
                )
            except Exception as e:
                logger.warning(f"Could not format speech for replayed apply: {e}")

            return ProposalApplyResponse(
                proposal_id=prop.id,
                workflow_id=wf.id,
                activity_id=applied_act.id,
                is_replayed=True,
                is_purged=False,
                applied_at=prop.applied_at or prop.updated_at,
                message="Proposal was already applied. Replaying committed outcome.",
                speech=speech_meta,
            )

        # 4. Check terminal / invalid states
        if prop.status == AssistantProposalState.REJECTED.value:
            raise HTTPException(
                status_code=409, detail="Proposal was already rejected and cannot be applied."
            )
        if prop.status == AssistantProposalState.SUPERSEDED.value:
            raise HTTPException(
                status_code=409, detail="Proposal was superseded by a newer request."
            )

        # 5. Check expiry on workflow and proposal
        prop_expires = ensure_utc(prop.expires_at)
        if (prop_expires and prop_expires <= utc_now()) or cls.enforce_expiry_on_workflow(db, wf):
            prop.status = AssistantProposalState.EXPIRED.value
            prop.updated_at = utc_now()
            db.commit()
            raise HTTPException(
                status_code=409, detail="Proposal has expired and cannot be applied."
            )

        now = utc_now()

        # 6. Re-validate domain state and execute atomic mutation
        if prop.operation == "create_activity":
            pc = prop.proposed_changes
            try:
                create_req = ManualCreateActivityRequest(
                    title=pc.get("title", ""),
                    description=pc.get("description"),
                    location=pc.get("location"),
                    subject_type=SubjectTypeEnum(pc.get("subject_type", "adult")),
                    subject_child_id=uuid.UUID(pc["subject_child_id"]) if pc.get("subject_child_id") else None,
                    scheduled_date=datetime.fromisoformat(pc["scheduled_date"]).date() if pc.get("scheduled_date") else None,
                    scheduled_start=datetime.fromisoformat(pc["scheduled_start"]) if pc.get("scheduled_start") else None,
                    scheduled_end=datetime.fromisoformat(pc["scheduled_end"]) if pc.get("scheduled_end") else None,
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=422, detail=f"Domain validation failed on create: {str(exc)}"
                )

            # Re-verify subject write permission
            ActivityService.verify_subject_write_permission(
                db, household_id, actor.id, create_req.subject_type, create_req.subject_child_id
            )

            # Apply via ActivityService.create_activity
            activity, _ = ActivityService.create_activity(
                db=db,
                household_id=household_id,
                actor=actor,
                req=create_req,
            )
            applied_activity_id = activity.id

        elif prop.operation == "update_activity":
            if not prop.target_activity_id or prop.target_version is None:
                raise HTTPException(
                    status_code=422, detail="Update proposal is missing target activity reference or expected version."
                )

            # Re-fetch target activity with lock
            target_act = db.execute(
                select(Activity)
                .where(
                    Activity.id == prop.target_activity_id,
                    Activity.household_id == household_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if not target_act:
                raise HTTPException(
                    status_code=404, detail="Target activity no longer exists."
                )

            # Concurrency check: Target activity version must match expected version
            if target_act.version != prop.target_version:
                raise HTTPException(
                    status_code=409,
                    detail=f"Target activity was modified since proposal review (expected version {prop.target_version}, current is {target_act.version}).",
                )

            pc = prop.proposed_changes
            try:
                update_req = ManualUpdateActivityRequest(
                    expected_version=prop.target_version,
                    title=pc.get("title"),
                    description=pc.get("description"),
                    location=pc.get("location"),
                    status=ActivityStatusEnum(pc["status"]) if pc.get("status") else None,
                    scheduled_date=datetime.fromisoformat(pc["scheduled_date"]).date() if pc.get("scheduled_date") else None,
                    scheduled_start=datetime.fromisoformat(pc["scheduled_start"]) if pc.get("scheduled_start") else None,
                    scheduled_end=datetime.fromisoformat(pc["scheduled_end"]) if pc.get("scheduled_end") else None,
                    clear_fields=prop.clear_fields or [],
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=422, detail=f"Domain validation failed on update: {str(exc)}"
                )

            # Apply via ActivityService.update_activity
            activity = ActivityService.update_activity(
                db=db,
                household_id=household_id,
                actor=actor,
                activity_id=target_act.id,
                req=update_req,
            )
            applied_activity_id = activity.id

        elif prop.operation == "report_progress":
            if not prop.target_activity_id or prop.target_version is None:
                raise HTTPException(
                    status_code=422, detail="Report progress proposal is missing target activity reference or expected version."
                )

            target_act = db.execute(
                select(Activity)
                .where(
                    Activity.id == prop.target_activity_id,
                    Activity.household_id == household_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if not target_act:
                raise HTTPException(
                    status_code=404, detail="Target activity no longer exists."
                )

            if target_act.version != prop.target_version:
                raise HTTPException(
                    status_code=409,
                    detail=f"Target activity was modified since proposal review (expected version {prop.target_version}, current is {target_act.version}).",
                )

            pc = prop.proposed_changes
            try:
                occ_dt = datetime.fromisoformat(pc["occurrence_time"]) if pc.get("occurrence_time") else None
                report_req = ProgressReportRequest(
                    progress_kind=ProgressKindEnum(pc["progress_kind"]),
                    amount=pc["amount"],
                    unit=ProgressUnitEnum(pc["unit"]),
                    occurrence_time=occ_dt,
                    note=pc.get("note"),
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=422, detail=f"Domain validation failed on progress report: {str(exc)}"
                )

            # Apply via ProgressService.report_progress
            report, _ = ProgressService.report_progress(
                db=db,
                household_id=household_id,
                activity_id=target_act.id,
                actor=actor,
                req=report_req,
            )
            applied_activity_id = target_act.id
            activity = target_act

        elif prop.operation == "correct_progress":
            if not prop.target_activity_id or prop.target_version is None:
                raise HTTPException(
                    status_code=422, detail="Correct progress proposal is missing target activity reference or expected version."
                )

            target_act = db.execute(
                select(Activity)
                .where(
                    Activity.id == prop.target_activity_id,
                    Activity.household_id == household_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if not target_act:
                raise HTTPException(
                    status_code=404, detail="Target activity no longer exists."
                )

            if target_act.version != prop.target_version:
                raise HTTPException(
                    status_code=409,
                    detail=f"Target activity was modified since proposal review (expected version {prop.target_version}, current is {target_act.version}).",
                )

            pc = prop.proposed_changes
            target_report_id_str = pc.get("target_report_id")
            if not target_report_id_str:
                raise HTTPException(status_code=422, detail="Missing target_report_id for correction.")
            target_report_id = uuid.UUID(target_report_id_str)

            try:
                occ_dt = datetime.fromisoformat(pc["occurrence_time"]) if pc.get("occurrence_time") else None
                correction_req = ProgressCorrectionRequest(
                    expected_version=pc.get("report_expected_version", 1),
                    amount=pc["amount"],
                    unit=ProgressUnitEnum(pc["unit"]),
                    occurrence_time=occ_dt,
                    note=pc.get("note"),
                    correction_reason=pc.get("correction_reason"),
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=422, detail=f"Domain validation failed on progress correction: {str(exc)}"
                )

            # Apply via ProgressService.correct_progress
            new_report = ProgressService.correct_progress(
                db=db,
                household_id=household_id,
                activity_id=target_act.id,
                report_id=target_report_id,
                actor=actor,
                req=correction_req,
            )
            applied_activity_id = target_act.id
            activity = target_act

        elif prop.operation == "complete_activity":
            if not prop.target_activity_id or prop.target_version is None:
                raise HTTPException(
                    status_code=422, detail="Complete activity proposal is missing target activity reference or expected version."
                )

            target_act = db.execute(
                select(Activity)
                .where(
                    Activity.id == prop.target_activity_id,
                    Activity.household_id == household_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if not target_act:
                raise HTTPException(
                    status_code=404, detail="Target activity no longer exists."
                )

            if target_act.version != prop.target_version:
                raise HTTPException(
                    status_code=409,
                    detail=f"Target activity was modified since proposal review (expected version {prop.target_version}, current is {target_act.version}).",
                )

            pc = prop.proposed_changes
            comp_dt = datetime.fromisoformat(pc["completion_time"]) if pc.get("completion_time") else None
            complete_req = ActivityCompleteRequest(
                expected_version=prop.target_version,
                completion_time=comp_dt,
            )

            # Apply via ProgressService.complete_activity
            activity = ProgressService.complete_activity(
                db=db,
                household_id=household_id,
                activity_id=target_act.id,
                actor=actor,
                req=complete_req,
            )
            applied_activity_id = activity.id

        elif prop.operation == "reopen_activity":
            if not prop.target_activity_id or prop.target_version is None:
                raise HTTPException(
                    status_code=422, detail="Reopen activity proposal is missing target activity reference or expected version."
                )

            target_act = db.execute(
                select(Activity)
                .where(
                    Activity.id == prop.target_activity_id,
                    Activity.household_id == household_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if not target_act:
                raise HTTPException(
                    status_code=404, detail="Target activity no longer exists."
                )

            if target_act.version != prop.target_version:
                raise HTTPException(
                    status_code=409,
                    detail=f"Target activity was modified since proposal review (expected version {prop.target_version}, current is {target_act.version}).",
                )

            pc = prop.proposed_changes
            reopen_req = ActivityReopenRequest(
                expected_version=prop.target_version,
                target_status=ActivityStatusEnum(pc.get("target_status", "planned")),
            )

            # Apply via ProgressService.reopen_activity
            activity = ProgressService.reopen_activity(
                db=db,
                household_id=household_id,
                activity_id=target_act.id,
                actor=actor,
                req=reopen_req,
            )
            applied_activity_id = activity.id

        elif prop.operation == "cancel_activity":
            if not prop.target_activity_id or prop.target_version is None:
                raise HTTPException(
                    status_code=422, detail="Cancel activity proposal is missing target activity reference or expected version."
                )

            target_act = db.execute(
                select(Activity)
                .where(
                    Activity.id == prop.target_activity_id,
                    Activity.household_id == household_id,
                )
                .with_for_update()
            ).scalar_one_or_none()

            if not target_act:
                raise HTTPException(
                    status_code=404, detail="Target activity no longer exists."
                )

            if target_act.version != prop.target_version:
                raise HTTPException(
                    status_code=409,
                    detail=f"Target activity was modified since proposal review (expected version {prop.target_version}, current is {target_act.version}).",
                )

            if target_act.status == ActivityStatus.CANCELLED.value:
                raise HTTPException(
                    status_code=409,
                    detail="Target activity is already cancelled.",
                )

            # Dedicated cancellation: transitions status ONLY; never clears schedule/location/description or marks completion.
            cancel_req = ManualUpdateActivityRequest(
                expected_version=prop.target_version,
                status=ActivityStatusEnum.CANCELLED,
            )
            activity = ActivityService.update_activity(
                db=db,
                household_id=household_id,
                actor=actor,
                activity_id=target_act.id,
                req=cancel_req,
            )
            # Invalidate any granted travel consent on lifecycle cancellation when table is present
            from sqlalchemy import inspect as sa_inspect
            from app.modules.journeys.models import ActivityTravelConsent
            from app.modules.journeys.service import TravelConsentService

            if sa_inspect(db.connection()).has_table(ActivityTravelConsent.__tablename__):
                consent_rec = db.execute(
                    select(ActivityTravelConsent).where(
                        ActivityTravelConsent.activity_id == activity.id
                    )
                ).scalar_one_or_none()
                if consent_rec is not None:
                    TravelConsentService.invalidate_on_lifecycle_or_material_change(consent_rec)
            applied_activity_id = activity.id
        else:
            raise HTTPException(
                status_code=422, detail=f"Unsupported proposal operation: {prop.operation}"
            )

        # 7. Update proposal and workflow status atomically
        prop.status = AssistantProposalState.APPLIED.value
        prop.applied_activity_id = applied_activity_id
        prop.applied_at = now
        prop.updated_at = now

        wf.status = AssistantWorkflowState.APPLIED.value
        wf.updated_at = now
        db.flush()

        # Phase 3B.1: If there is an active conversation associated with this actor & household,
        # establish activity focus for the successfully applied activity
        try:
            from app.ai.conversation_service import ConversationService
            from app.ai.models import Conversation, ConversationState, FocusSourceEnum
            conv = db.execute(
                select(Conversation)
                .where(
                    Conversation.household_id == household_id,
                    Conversation.actor_user_id == actor.id,
                    Conversation.status == ConversationState.ACTIVE.value,
                )
                .order_by(Conversation.created_at.desc())
            ).scalars().first()
            if conv and activity:
                ConversationService.set_activity_focus(
                    db=db,
                    conversation=conv,
                    activity=activity,
                    focus_source=FocusSourceEnum.APPLIED_ACTIVITY,
                    source_workflow_id=wf.id,
                    now=now,
                )
        except Exception as e:
            logger.warning(f"Could not auto-set conversation focus on apply: {e}")

        # Attach speech metadata safely
        speech_meta = None
        try:
            from app.ai.speech_formatter import SpeechFormatter
            effective_op = (
                "cancel"
                if prop.operation == "cancel_activity"
                or (
                    prop.operation == "update_activity"
                    and isinstance(prop.proposed_changes, dict)
                    and prop.proposed_changes.get("status") == "cancelled"
                )
                else prop.operation
            )
            speech_meta = SpeechFormatter.format_apply_outcome(
                outcome=ProposalApplyResponse(
                    proposal_id=prop.id,
                    workflow_id=wf.id,
                    activity_id=applied_activity_id,
                    is_replayed=False,
                    applied_at=now,
                    message="Proposal successfully applied and activity committed.",
                ),
                activity_title=getattr(activity, "title", None),
                operation=effective_op,
            )
        except Exception as e:
            logger.warning(f"Could not format speech for apply outcome: {e}")

        return ProposalApplyResponse(
            proposal_id=prop.id,
            workflow_id=wf.id,
            activity_id=applied_activity_id,
            is_replayed=False,
            applied_at=now,
            message="Proposal successfully applied and activity committed.",
            speech=speech_meta,
        )

    @classmethod
    def reject_proposal(
        cls,
        db: Session,
        household_id: uuid.UUID,
        proposal_id: uuid.UUID,
        actor: User,
        expected_revision: int,
        reason: str | None = None,
    ) -> ProposalRejectResponse:
        """
        Discards a pending proposal without creating, editing, or deleting any saved activities.
        """
        ActivityService.verify_active_membership(db, household_id, actor.id)

        prop = db.execute(
            select(AssistantProposal)
            .where(
                AssistantProposal.id == proposal_id,
                AssistantProposal.household_id == household_id,
            )
            .with_for_update()
        ).scalar_one_or_none()

        if not prop:
            raise HTTPException(
                status_code=404, detail="Proposal not found or access denied."
            )

        if prop.actor_user_id != actor.id:
            raise HTTPException(
                status_code=404, detail="Proposal not found or access denied."
            )

        wf = db.get(AssistantWorkflow, prop.workflow_id)
        if not wf:
            raise HTTPException(
                status_code=404, detail="Workflow not found or access denied."
            )

        if wf.revision != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Stale workflow revision. Expected {expected_revision}, but current is {wf.revision}.",
            )

        # If already applied, cannot reject
        if prop.status == AssistantProposalState.APPLIED.value:
            raise HTTPException(
                status_code=409,
                detail="Proposal has already been applied and cannot be rejected.",
            )

        now = utc_now()

        # Idempotent rejection: if already rejected, return stable success
        if prop.status == AssistantProposalState.REJECTED.value:
            return ProposalRejectResponse(
                proposal_id=prop.id,
                workflow_id=wf.id,
                rejected_at=prop.updated_at,
                message="Proposal was already rejected.",
            )

        prop.status = AssistantProposalState.REJECTED.value
        prop.updated_at = now

        wf.status = AssistantWorkflowState.REJECTED.value
        wf.updated_at = now
        db.flush()

        speech_meta = None
        try:
            from app.ai.speech_formatter import SpeechFormatter
            speech_meta = SpeechFormatter.format_reject_outcome(
                ProposalRejectResponse(
                    proposal_id=prop.id,
                    workflow_id=wf.id,
                    rejected_at=now,
                    message="Proposal has been rejected and discarded. No activity changes were saved.",
                )
            )
        except Exception as e:
            logger.warning(f"Could not format speech for reject outcome: {e}")

        return ProposalRejectResponse(
            proposal_id=prop.id,
            workflow_id=wf.id,
            rejected_at=now,
            message="Proposal has been rejected and discarded. No activity changes were saved.",
            speech=speech_meta,
        )
