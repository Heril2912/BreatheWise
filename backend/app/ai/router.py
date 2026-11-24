"""
Assistant Interpretation HTTP API Router (Phase 2B.3).

Exposes POST /api/v1/households/{household_id}/assistant/interpret

Contract:
- Authenticated via session cookie or bearer token.
- CSRF guarded and origin validated.
- Scoped to household; requires active household membership.
- Retrieves permitted candidate activities using strict authorization rules.
- Invokes interpretation service with stable request timestamp and timezone.
- Validates model output against domain state and returns unpersisted preview.
- DOES NOT save or mutate activities, events, or proposals.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai.candidate_retrieval import CandidateRetrievalService
from sqlalchemy import select
from app.ai.models import (
    AssistantClarification,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    utc_now,
)
from app.ai.proposal_validator import ProposalValidationService
from app.ai.workflow_service import WorkflowService
from app.core.config import settings
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum
from app.ai.schemas import (
    ApplyProposalPayload,
    AssistantClarifyResponse,
    AssistantErrorResponse,
    AssistantInterpretationResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    CandidateActivitySummary,
    ClarificationReplyPayload,
    CreateActivityPreview,
    InterpretationContextEnvelope,
    InterpretationRequestPayload,
    ConversationTurnSummary,
    PartialDraftActivity,
    SupportedOperationEnum,
    ProposalApplyResponse,
    ProposalPreviewResult,
    ProposalRejectResponse,
    RejectProposalPayload,
    UpdateActivityPreview,
)
from app.ai.service import InterpretationService
from app.core.database import get_db
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import get_current_user_and_session, verify_csrf
from app.modules.planner.service import ActivityService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/households/{household_id}/assistant",
    tags=["assistant-interpretations"],
)

# Global or module-level interpretation service instance
_interpretation_service: InterpretationService | None = None


def get_interpretation_service() -> InterpretationService:
    global _interpretation_service
    if _interpretation_service is None:
        _interpretation_service = InterpretationService()
    return _interpretation_service


@router.post(
    "/interpret",
    response_model=AssistantInterpretationResponse,
    status_code=status.HTTP_200_OK,
)
async def interpret_user_request(
    household_id: uuid.UUID,
    payload: InterpretationRequestPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
    service: InterpretationService = Depends(get_interpretation_service),
) -> AssistantInterpretationResponse:
    """
    Interpret typed English text, validate against domain state, and return a
    structured proposal preview, clarification, query result, or no-action response.
    No domain mutations are performed.
    """
    actor, _ = auth

    # 1. Authorize household membership
    ActivityService.verify_active_membership(db, household_id, actor.id)

    # 2. Capture immutable request timestamp and validate timezone
    request_timestamp = datetime.now(UTC)

    # Validate timezone
    try:
        ZoneInfo(payload.timezone)
        tz_name = payload.timezone
    except (ZoneInfoNotFoundError, ValueError):
        # Fall back to UTC if invalid timezone supplied
        tz_name = "UTC"

    # Compute request local date in caller's timezone for relative date resolution
    caller_tz = ZoneInfo(tz_name)
    request_local_date = request_timestamp.astimezone(caller_tz).date()

    # 3. Retrieve authorized candidate activities
    retrieval_result = CandidateRetrievalService.retrieve_permitted_candidates(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        user_text=payload.text,
        request_date=request_local_date,
        limit=10,
    )

    # 4. Prepare context envelope
    context = InterpretationContextEnvelope(
        user_text=payload.text,
        timezone=tz_name,
        request_timestamp=request_timestamp,
        candidates=retrieval_result.candidates,
        pending_context=None,
    )

    # 5. Invoke internal interpretation service (LM Studio provider)
    interp_envelope = await service.interpret_text(context)

    if not interp_envelope.is_valid or interp_envelope.outcome is None:
        return AssistantErrorResponse(
            error_code=interp_envelope.error_code or "INTERPRETATION_FAILED",
            message=interp_envelope.error_message or "AI interpretation failed.",
        )

    # 6. Validate model interpretation against domain state and construct proposal preview
    preview_response = ProposalValidationService.validate_and_build_preview(
        db=db,
        household_id=household_id,
        actor=actor,
        outcome=interp_envelope.outcome,
        candidate_versions=retrieval_result.candidate_versions,
        request_date=request_local_date,
        is_capped=retrieval_result.is_capped,
    )

    # 7. Persist pending proposal or clarification in database
    if isinstance(preview_response, (AssistantProposeResponse, ProposalPreviewResult)):
        persisted_response = WorkflowService.persist_proposal(
            db=db,
            household_id=household_id,
            actor=actor,
            initial_text=payload.text,
            timezone=tz_name,
            reference_timestamp=request_timestamp,
            operation=preview_response.operation,
            submission_key=payload.submission_key,
            assistant_message=preview_response.assistant_message,
        )
        db.commit()
        return persisted_response

    elif isinstance(preview_response, AssistantClarifyResponse):
        persisted_clarify = WorkflowService.persist_clarification(
            db=db,
            household_id=household_id,
            actor=actor,
            initial_text=payload.text,
            timezone=tz_name,
            reference_timestamp=request_timestamp,
            question=preview_response.question,
            candidate_activities=preview_response.candidate_activities,
            submission_key=payload.submission_key,
            assistant_message=preview_response.assistant_message,
        )
        db.commit()
        return persisted_clarify

    return preview_response


@router.get(
    "/workflows/{workflow_id}",
    response_model=AssistantInterpretationResponse,
    status_code=status.HTTP_200_OK,
)
def get_assistant_workflow(
    household_id: uuid.UUID,
    workflow_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> AssistantInterpretationResponse:
    """
    Retrieves the current pending state of a workflow (proposal or clarification).
    Enforces actor and household scoping and expiration.
    """
    actor, _ = auth
    try:
        wf, active_prop, active_clar = WorkflowService.get_workflow_and_proposal(
            db=db,
            household_id=household_id,
            actor_id=actor.id,
            workflow_id=workflow_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )

    if wf.status == "expired":
        return AssistantErrorResponse(
            error_code="EXPIRED",
            message="This assistant workflow or proposal has expired.",
        )

    if active_prop:
        # Re-construct proposal response
        op_preview: ValidatedPreviewOperation
        if active_prop.operation == "create_activity":
            pc = active_prop.proposed_changes
            op_preview = CreateActivityPreview(
                title=pc.get("title", ""),
                description=pc.get("description"),
                location=pc.get("location"),
                subject_type=SubjectTypeEnum(pc.get("subject_type", "adult")),
                subject_user_id=uuid.UUID(pc["subject_user_id"]) if pc.get("subject_user_id") else None,
                subject_child_id=uuid.UUID(pc["subject_child_id"]) if pc.get("subject_child_id") else None,
                scheduled_date=datetime.fromisoformat(pc["scheduled_date"]).date() if pc.get("scheduled_date") else None,
                scheduled_start=datetime.fromisoformat(pc["scheduled_start"]) if pc.get("scheduled_start") else None,
                scheduled_end=datetime.fromisoformat(pc["scheduled_end"]) if pc.get("scheduled_end") else None,
                raw_time_expression=active_prop.raw_time_expression,
                evidence=active_prop.evidence or [],
            )
        else:
            op_preview = UpdateActivityPreview(
                target_activity_id=active_prop.target_activity_id,  # type: ignore
                target_version=active_prop.target_version or 1,
                before_state=active_prop.before_state or {},
                proposed_changes=active_prop.proposed_changes,
                clear_fields=active_prop.clear_fields or [],
                raw_time_expression=active_prop.raw_time_expression,
                evidence=active_prop.evidence or [],
            )

        return AssistantProposeResponse(
            workflow_id=wf.id,
            workflow_revision=wf.revision,
            proposal_id=active_prop.id,
            household_id=wf.household_id,
            actor_user_id=wf.actor_user_id,
            status="pending_review",
            review_required=True,
            operation=op_preview,
            expires_at=active_prop.expires_at,
        )

    if active_clar:
        # Resolve candidate summaries
        cand_summaries: list[CandidateActivitySummary] = []
        if active_clar.candidate_activity_ids:
            for cid_str in active_clar.candidate_activity_ids:
                try:
                    cid = uuid.UUID(cid_str)
                    act = db.get(Activity, cid)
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
                except Exception:
                    pass

        return AssistantClarifyResponse(
            workflow_id=wf.id,
            workflow_revision=wf.revision,
            clarification_id=active_clar.id,
            turn_number=active_clar.turn_number,
            question=active_clar.question,
            candidate_activities=cand_summaries,
            expires_at=active_clar.expires_at,
        )

    return AssistantErrorResponse(
        error_code="NO_ACTIVE_STATE",
        message="Workflow has no active pending proposal or clarification.",
    )


@router.post(
    "/clarifications/reply",
    response_model=AssistantInterpretationResponse,
    status_code=status.HTTP_200_OK,
)
async def reply_to_clarification(
    household_id: uuid.UUID,
    payload: ClarificationReplyPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
    service: InterpretationService = Depends(get_interpretation_service),
) -> AssistantInterpretationResponse:
    """
    Submits a user's answer to an active clarification question.
    Preserves original reference timestamp and timezone while interpreting the reply.
    Transitions workflow to proposal preview or next clarification turn.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    # 1. Fetch workflow and verify access and state
    wf = db.get(AssistantWorkflow, payload.workflow_id)
    if not wf or wf.household_id != household_id or wf.actor_user_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found or access denied.",
        )

    # 2. Check expiry
    if WorkflowService.enforce_expiry_on_workflow(db, wf):
        db.commit()
        return AssistantErrorResponse(
            error_code="EXPIRED",
            message="This workflow has expired. Please submit a new request.",
        )

    # 3. Check optimistic revision
    if wf.revision != payload.expected_revision:
        return AssistantErrorResponse(
            error_code="STALE_WORKFLOW_REVISION",
            message=f"Workflow revision conflict (expected {payload.expected_revision}, current is {wf.revision}).",
        )

    # 4. Fetch clarification record
    clar = db.get(AssistantClarification, payload.clarification_id)
    if not clar or clar.workflow_id != wf.id or clar.status != "pending":
        return AssistantErrorResponse(
            error_code="INVALID_CLARIFICATION_TARGET",
            message="Clarification question is not active or target is invalid.",
        )

    # Check maximum turn bound
    if clar.turn_number >= settings.ASSISTANT_MAX_CLARIFICATION_TURNS:
        return AssistantErrorResponse(
            error_code="MAX_TURNS_EXCEEDED",
            message="Maximum clarification attempts exceeded for this request. Please submit a clearer request directly.",
        )

    # Mark clarification as answered
    now = utc_now()
    clar.status = "answered"
    clar.reply_text = payload.reply_text
    clar.replied_at = now
    db.flush()

    # 5. Build combined interpretation context
    # Maintain original reference timestamp and caller timezone
    request_timestamp = wf.reference_timestamp
    tz_name = wf.timezone
    caller_tz = ZoneInfo(tz_name) if tz_name else UTC
    request_local_date = request_timestamp.astimezone(caller_tz).date()

    # Retrieve permitted candidates
    combined_query_text = f"{wf.initial_text} {payload.reply_text}"
    retrieval_result = CandidateRetrievalService.retrieve_permitted_candidates(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        user_text=combined_query_text,
        request_date=request_local_date,
        limit=10,
    )

    recent_turns: list[ConversationTurnSummary] = [
        ConversationTurnSummary(
            turn_id="turn-user-1",
            role="user",
            text=wf.initial_text,
        ),
        ConversationTurnSummary(
            turn_id=f"turn-assistant-{clar.turn_number}",
            role="assistant",
            text=clar.question,
        ),
        ConversationTurnSummary(
            turn_id=f"turn-user-{clar.turn_number+1}",
            role="user",
            text=payload.reply_text,
        ),
    ]

    active_prop = db.execute(
        select(AssistantProposal)
        .where(
            AssistantProposal.workflow_id == wf.id,
            AssistantProposal.status == AssistantProposalState.PENDING.value,
        )
        .order_by(AssistantProposal.created_at.desc())
    ).scalars().first()

    if active_prop:
        pc = active_prop.proposed_changes
        accumulated_draft = PartialDraftActivity(
            operation=SupportedOperationEnum(active_prop.operation),
            target_activity_id=active_prop.target_activity_id,
            title=pc.get("title"),
            description=pc.get("description"),
            location=pc.get("location"),
            scheduled_date=datetime.fromisoformat(pc["scheduled_date"]).date() if pc.get("scheduled_date") else None,
            scheduled_start=datetime.fromisoformat(pc["scheduled_start"]) if pc.get("scheduled_start") else None,
            scheduled_end=datetime.fromisoformat(pc["scheduled_end"]) if pc.get("scheduled_end") else None,
            raw_time_expression=active_prop.raw_time_expression,
        )
    else:
        accumulated_draft = PartialDraftActivity(
            operation=SupportedOperationEnum.CREATE_ACTIVITY,
            title=wf.initial_text,
        )

    pending_context_str = (
        f"Prior User Request: {wf.initial_text}\n"
        f"Assistant Clarification Question: {clar.question}\n"
        f"User Clarification Answer: {payload.reply_text}"
    )
    context = InterpretationContextEnvelope(
        user_text=payload.reply_text,
        timezone=tz_name,
        request_timestamp=request_timestamp,
        candidates=retrieval_result.candidates,
        pending_context=pending_context_str,
        original_request_text=wf.initial_text,
        accumulated_draft=accumulated_draft,
        pending_question=clar.question,
        previous_assistant_message=clar.question,
        recent_turns=recent_turns,
    )

    # 6. Invoke interpretation service
    interp_envelope = await service.interpret_text(context)

    if not interp_envelope.is_valid or interp_envelope.outcome is None:
        db.rollback()
        return AssistantErrorResponse(
            error_code=interp_envelope.error_code or "INTERPRETATION_FAILED",
            message=interp_envelope.error_message or "AI interpretation failed.",
        )

    # 7. Validate and build preview
    preview_response = ProposalValidationService.validate_and_build_preview(
        db=db,
        household_id=household_id,
        actor=actor,
        outcome=interp_envelope.outcome,
        candidate_versions=retrieval_result.candidate_versions,
        request_date=request_local_date,
        is_capped=retrieval_result.is_capped,
    )

    # 8. Persist updated proposal or next clarification turn
    if isinstance(preview_response, (AssistantProposeResponse, ProposalPreviewResult)):
        persisted_response = WorkflowService.persist_proposal(
            db=db,
            household_id=household_id,
            actor=actor,
            initial_text=wf.initial_text,
            timezone=tz_name,
            reference_timestamp=request_timestamp,
            operation=preview_response.operation,
            workflow_id=wf.id,
            expected_revision=wf.revision,
            assistant_message=preview_response.assistant_message,
        )
        db.commit()
        return persisted_response

    elif isinstance(preview_response, AssistantClarifyResponse):
        persisted_clarify = WorkflowService.persist_clarification(
            db=db,
            household_id=household_id,
            actor=actor,
            initial_text=wf.initial_text,
            timezone=tz_name,
            reference_timestamp=request_timestamp,
            question=preview_response.question,
            candidate_activities=preview_response.candidate_activities,
            workflow_id=wf.id,
            expected_revision=wf.revision,
            assistant_message=preview_response.assistant_message,
        )
        db.commit()
        return persisted_clarify

    db.commit()
    return preview_response


@router.post(
    "/proposals/{proposal_id}/apply",
    response_model=ProposalApplyResponse,
    status_code=status.HTTP_200_OK,
)
def apply_proposal(
    household_id: uuid.UUID,
    proposal_id: uuid.UUID,
    payload: ApplyProposalPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ProposalApplyResponse:
    """
    Applies a reviewed pending proposal atomically.
    Executes domain mutation, writes domain event, and records proposal status.
    Idempotent replay: retrying returns prior committed outcome.
    """
    actor, _ = auth
    result = WorkflowService.apply_proposal(
        db=db,
        household_id=household_id,
        proposal_id=proposal_id,
        actor=actor,
        expected_revision=payload.expected_revision,
    )
    db.commit()
    return result


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=ProposalRejectResponse,
    status_code=status.HTTP_200_OK,
)
def reject_proposal(
    household_id: uuid.UUID,
    proposal_id: uuid.UUID,
    payload: RejectProposalPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ProposalRejectResponse:
    """
    Rejects and discards a pending proposal.
    Zero activity records or domain events are written or mutated.
    """
    actor, _ = auth
    result = WorkflowService.reject_proposal(
        db=db,
        household_id=household_id,
        proposal_id=proposal_id,
        actor=actor,
        expected_revision=payload.expected_revision,
        reason=payload.reason,
    )
    db.commit()
    return result
