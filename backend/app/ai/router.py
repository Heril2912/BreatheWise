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

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.candidate_retrieval import CandidateRetrievalService
from app.ai.environmental_evaluator import (
    AdviceSeverity,
    EnvironmentalEvaluationResult,
    EvaluationStatus,
)
from app.ai.environmental_pipeline import (
    answer_environmental_question,
    classify_environmental_question,
    evaluate_proposal_environment,
    evaluate_update_proposal_environment,
)
from app.ai.environmental_resolver import GeoPoint
from app.ai.exceptions import (
    AudioConversionTimeoutError,
    AudioCorruptError,
    AudioDurationExceededError,
    AudioPayloadTooLargeError,
    SpeechProviderBusyError,
    SpeechProviderResponseError,
    SpeechProviderTimeoutError,
    SpeechProviderUnavailableError,
    TTSProviderBusyError,
    TTSProviderDisabledError,
    TTSProviderResponseError,
    TTSProviderTimeoutError,
    TTSProviderUnavailableError,
    UnsupportedAudioFormatError,
)
from app.ai.kokoro_adapter import KokoroAdapter
from app.ai.models import (
    AssistantClarification,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    utc_now,
)
from app.ai.proposal_validator import ProposalValidationService
from app.ai.schemas import (
    ApplyProposalPayload,
    AssistantClarifyResponse,
    AssistantEnvironmentalReadResponse,
    AssistantErrorResponse,
    AssistantInterpretationResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    CancelActivityPreview,
    CandidateActivitySummary,
    ClarificationReplyPayload,
    ConversationFocusSelectPayload,
    ConversationResetPayload,
    ConversationResetResponse,
    ConversationSessionEndPayload,
    ConversationSessionOut,
    ConversationSessionPolicyUpdatePayload,
    ConversationSessionStartPayload,
    ConversationStateOut,
    ConversationTurnRequestPayload,
    ConversationTurnResponse,
    ConversationTurnSummary,
    CreateActivityPreview,
    InterpretationContextEnvelope,
    InterpretationRequestPayload,
    PartialDraftActivity,
    ProposalApplyResponse,
    ProposalPreviewResult,
    ProposalRejectResponse,
    RawProposeDecision,
    RejectProposalPayload,
    SpeechSynthesisRequestPayload,
    SupportedOperationEnum,
    TranscriptResult,
    UpdateActivityPreview,
    ValidatedPreviewOperation,
    extract_activity_context,
)
from app.ai.service import InterpretationService
from app.ai.voice_service import VoiceTranscriptionService
from app.ai.workflow_service import WorkflowService
from app.core.config import settings
from app.core.database import get_db
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import get_current_user_and_session, verify_csrf
from app.modules.planner.models import Activity
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum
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


async def close_interpretation_service() -> None:
    global _interpretation_service
    if _interpretation_service is not None:
        await _interpretation_service.aclose()
        _interpretation_service = None


@router.get(
    "/readiness",
    status_code=status.HTTP_200_OK,
)
def get_assistant_readiness(
    household_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """
    Authenticated, non-quota-consuming readiness status for the active AI provider.
    Never calls Gemini or serializes secrets.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.guardrails import is_placeholder_secret

    provider = settings.LLM_PROVIDER
    if not settings.AI_INTERPRETATION_ENABLED:
        return {
            "provider": provider,
            "model": settings.GEMINI_MODEL if provider == "gemini" else settings.LMSTUDIO_MODEL,
            "enabled": False,
            "configured": False,
            "status": "disabled",
        }

    if provider == "gemini":
        configured = not is_placeholder_secret(settings.GEMINI_API_KEY.get_secret_value())
        enabled = settings.GEMINI_ENABLED
        return {
            "provider": "gemini",
            "model": settings.GEMINI_MODEL,
            "thinking_level": settings.GEMINI_THINKING_LEVEL,
            "enabled": enabled,
            "configured": configured,
            "status": "ready" if (enabled and configured) else ("disabled" if not enabled else "unconfigured"),
        }

    configured = not is_placeholder_secret(settings.LMSTUDIO_API_KEY.get_secret_value())
    enabled = settings.LMSTUDIO_ENABLED
    return {
        "provider": "lmstudio",
        "model": settings.LMSTUDIO_MODEL,
        "enabled": enabled,
        "configured": configured,
        "status": "ready" if (enabled and configured) else ("disabled" if not enabled else "unconfigured"),
    }


def attach_speech_to_interpretation_response(
    resp: AssistantInterpretationResponse,
    tz_name: str | None = None,
) -> AssistantInterpretationResponse:
    """
    Safely attaches deterministic grounded speech metadata to an assistant response (Phase 5B.1).
    Never raises an exception or fails the primary response.
    """
    try:
        from app.ai.speech_formatter import SpeechFormatter

        if isinstance(resp, (AssistantProposeResponse, ProposalPreviewResult)):
            resp.speech = SpeechFormatter.format_proposal(resp, tz_name=tz_name)
        elif isinstance(resp, AssistantClarifyResponse):
            resp.speech = SpeechFormatter.format_clarification(resp)
        elif isinstance(resp, AssistantQueryResponse):
            resp.speech = SpeechFormatter.format_query(resp, tz_name=tz_name)
        elif isinstance(resp, AssistantEnvironmentalReadResponse):
            resp.speech = SpeechFormatter.format_environmental_read(resp)
        elif isinstance(resp, AssistantNoActionResponse):
            resp.speech = SpeechFormatter.format_no_action(resp)
        elif isinstance(resp, AssistantErrorResponse):
            resp.speech = SpeechFormatter.format_error(resp)
    except Exception as e:
        logger.warning(f"Could not attach speech to interpretation response: {e}")
    return resp


def _resolve_authorized_location_fallbacks(
    db: Session, actor: User, household_id: uuid.UUID
) -> tuple[GeoPoint | None, str | None, GeoPoint | None, str | None]:
    from app.modules.households.models import Household

    user_pt: GeoPoint | None = None
    user_label: str | None = None
    if (
        getattr(actor, "device_location_enabled", True)
        and actor.device_latitude is not None
        and actor.device_longitude is not None
    ):
        user_pt = GeoPoint(latitude=actor.device_latitude, longitude=actor.device_longitude)
        user_label = actor.device_location_label or "Approximate device area (fallback)"

    hh = db.get(Household, household_id)
    hh_pt: GeoPoint | None = None
    hh_label: str | None = None
    if hh is not None and hh.default_latitude is not None and hh.default_longitude is not None:
        hh_pt = GeoPoint(latitude=hh.default_latitude, longitude=hh.default_longitude)
        hh_label = hh.default_location_label or "Household default area"

    return user_pt, user_label, hh_pt, hh_label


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
    except ZoneInfoNotFoundError, ValueError:
        # Fall back to UTC if invalid timezone supplied
        tz_name = "UTC"

    # Phase 5C: Explicit read-only environmental question route (never mutates activities)
    env_q_kind = classify_environmental_question(payload.text)
    if env_q_kind is not None:
        u_pt, u_lbl, h_pt, h_lbl = _resolve_authorized_location_fallbacks(db, actor, household_id)
        return await answer_environmental_question(
            db,
            text=payload.text,
            question_kind=env_q_kind,
            household_timezone=tz_name,
            user_device_coordinates=u_pt,
            user_device_label=u_lbl,
            household_coordinates=h_pt,
            household_label=h_lbl,
            household_id=str(household_id),
            evaluated_at=request_timestamp,
        )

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

    # 4. Prepare context envelope with conversation focus and recent turns
    from app.ai.conversation_service import ConversationService

    active_conv = ConversationService.get_or_create_active_conversation(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        timezone=tz_name,
        now=request_timestamp,
    )
    validated_focus = ConversationService.get_validated_focus(
        db=db,
        conversation_id=active_conv.id,
        actor_id=actor.id,
        now=request_timestamp,
    )

    # If focus exists and candidates list doesn't include it, ensure candidate_versions has it
    if (
        validated_focus
        and validated_focus.activity_id not in retrieval_result.candidate_versions
    ):
        retrieval_result.candidate_versions[validated_focus.activity_id] = (
            validated_focus.observed_version
        )

    # Map recent conversation turns into summary turns for context
    recent_turn_summaries: list[ConversationTurnSummary] = []
    if active_conv.turns:
        for t in active_conv.turns[-settings.ASSISTANT_MAX_RECENT_TURNS :]:
            recent_turn_summaries.append(
                ConversationTurnSummary(
                    turn_id=str(t.id),
                    role=t.role,
                    text=t.content,
                )
            )

    context = InterpretationContextEnvelope(
        user_text=payload.text,
        timezone=tz_name,
        request_timestamp=request_timestamp,
        candidates=retrieval_result.candidates,
        current_focus=validated_focus,
        recent_turns=recent_turn_summaries,
        pending_context=None,
    )

    # 5. Invoke internal interpretation service (configured LLM provider)
    inflight_key = (
        f"interpret:{household_id}:{actor.id}:{payload.submission_key}"
        if payload.submission_key
        else None
    )
    interp_envelope = await service.interpret_text(
        context,
        user_id=str(actor.id),
        household_id=str(household_id),
        inflight_key=inflight_key,
    )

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
        user_text=payload.text,
        timezone=tz_name,
        current_focus_id=validated_focus.activity_id if validated_focus else None,
    )

    # 7. Persist pending proposal or clarification in database
    persisted_workflow_id = None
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
        persisted_workflow_id = persisted_response.workflow_id
        # Phase 4/5A/5B: Run pre-application environmental evaluation for create or relevant update proposals
        op_kind = getattr(persisted_response.operation, "operation", None)
        if op_kind in ("create_activity", "update_activity"):
            try:
                activity_ctx = (
                    extract_activity_context(interp_envelope.outcome)
                    if isinstance(interp_envelope.outcome, RawProposeDecision)
                    else None
                )
                with db.begin_nested():
                    u_pt, u_lbl, h_pt, h_lbl = _resolve_authorized_location_fallbacks(db, actor, household_id)
                    if op_kind == "create_activity":
                        env_eval = await evaluate_proposal_environment(
                            db,
                            outcome=persisted_response,
                            activity_context=activity_ctx,
                            household_timezone=tz_name,
                            user_device_coordinates=u_pt,
                            user_device_label=u_lbl,
                            household_coordinates=h_pt,
                            household_label=h_lbl,
                            household_id=str(household_id),
                        )
                    else:
                        env_eval = await evaluate_update_proposal_environment(
                            db,
                            op=persisted_response.operation,
                            activity_context=activity_ctx,
                            household_timezone=tz_name,
                            user_device_coordinates=u_pt,
                            user_device_label=u_lbl,
                            household_coordinates=h_pt,
                            household_label=h_lbl,
                            household_id=str(household_id),
                        )
                if env_eval.status != EvaluationStatus.NOT_NEEDED:
                    persisted_response.environmental_review = env_eval
                    if env_eval.requires_explicit_review and env_eval.official_category is not None:
                        from app.ai.speech_formatter import SpeechFormatter

                        s_title = getattr(persisted_response.operation, "title", None) or getattr(
                            persisted_response.operation, "activity_title", None
                        )
                        summary = SpeechFormatter.format_environmental_speech_summary(
                            env_eval,
                            activity_title=s_title,
                            scheduled_start=getattr(persisted_response.operation, "scheduled_start", None),
                            scheduled_date=getattr(persisted_response.operation, "scheduled_date", None),
                            tz_name=tz_name,
                        )
                        if summary:
                            persisted_response.assistant_message = f"{summary} Keep the original plan?"
            except Exception as env_exc:
                # Non-fatal: savepoint rolled back cleanly; surface truthful unavailable verdict
                logger.warning("Environmental evaluation skipped (non-fatal): %s", env_exc)
                persisted_response.environmental_review = EnvironmentalEvaluationResult(
                    status=EvaluationStatus.INVALID_OR_MISSING_DATA,
                    advice_severity=AdviceSeverity.NONE,
                    requires_explicit_review=False,
                    recommendation=(
                        "Air-quality check unavailable due to an internal configuration or data error. "
                        "Manual review is preserved without an air-quality verdict."
                    ),
                    evaluated_at=request_timestamp,
                )
        final_response = persisted_response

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
        persisted_workflow_id = persisted_clarify.workflow_id
        final_response = persisted_clarify
    else:
        final_response = preview_response

    # Phase 3B.1: Record user turn and assistant response turn in active conversation
    try:
        from app.ai.conversation_service import ConversationService

        conv = ConversationService.get_or_create_active_conversation(
            db=db,
            household_id=household_id,
            actor_id=actor.id,
            timezone=tz_name,
            now=request_timestamp,
        )
        ConversationService.record_turn(
            db=db,
            conversation=conv,
            role="user",
            content=payload.text,
            workflow_id=persisted_workflow_id,
            now=request_timestamp,
        )
        # Record assistant turn
        asst_msg = getattr(final_response, "assistant_message", None)
        if not asst_msg:
            if isinstance(final_response, AssistantClarifyResponse):
                asst_msg = final_response.question
            elif isinstance(final_response, AssistantNoActionResponse):
                asst_msg = final_response.reason
            elif isinstance(final_response, AssistantQueryResponse):
                asst_msg = f"Found {len(final_response.activities)} activities."
            elif isinstance(final_response, AssistantErrorResponse):
                asst_msg = final_response.message
            else:
                asst_msg = "Proposal generated."

        ConversationService.record_turn(
            db=db,
            conversation=conv,
            role="assistant",
            content=asst_msg,
            workflow_id=persisted_workflow_id,
            now=request_timestamp,
        )

        if persisted_workflow_id:
            conv.active_workflow_id = persisted_workflow_id
    except Exception as e:
        logger.warning(f"Could not record conversation turn: {e}")

    final_response = attach_speech_to_interpretation_response(final_response, tz_name=tz_name)
    db.commit()
    return final_response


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
                subject_user_id=uuid.UUID(pc["subject_user_id"])
                if pc.get("subject_user_id")
                else None,
                subject_child_id=uuid.UUID(pc["subject_child_id"])
                if pc.get("subject_child_id")
                else None,
                scheduled_date=datetime.fromisoformat(pc["scheduled_date"]).date()
                if pc.get("scheduled_date")
                else None,
                scheduled_start=datetime.fromisoformat(pc["scheduled_start"])
                if pc.get("scheduled_start")
                else None,
                scheduled_end=datetime.fromisoformat(pc["scheduled_end"])
                if pc.get("scheduled_end")
                else None,
                raw_time_expression=active_prop.raw_time_expression,
                evidence=active_prop.evidence or [],
            )
        elif active_prop.operation == "cancel_activity":
            bs = active_prop.before_state or {}
            pc = active_prop.proposed_changes or {}
            op_preview = CancelActivityPreview(
                target_activity_id=active_prop.target_activity_id,  # type: ignore
                target_version=active_prop.target_version or 1,
                activity_title=bs.get("activity_title", "Activity"),
                previous_status=ActivityStatusEnum(bs.get("previous_status", "planned")),
                reason=pc.get("reason"),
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

        return attach_speech_to_interpretation_response(
            AssistantProposeResponse(
                workflow_id=wf.id,
                workflow_revision=wf.revision,
                proposal_id=active_prop.id,
                household_id=wf.household_id,
                actor_user_id=wf.actor_user_id,
                status="pending_review",
                review_required=True,
                operation=op_preview,
                expires_at=active_prop.expires_at,
            ),
            tz_name=wf.timezone,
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
                except (ValueError, TypeError) as exc:
                    logger.debug("Skipping invalid candidate activity id %r: %s", cid_str, exc)

        return attach_speech_to_interpretation_response(
            AssistantClarifyResponse(
                workflow_id=wf.id,
                workflow_revision=wf.revision,
                clarification_id=active_clar.id,
                turn_number=active_clar.turn_number,
                question=active_clar.question,
                candidate_activities=cand_summaries,
                expires_at=active_clar.expires_at,
            ),
            tz_name=wf.timezone,
        )

    return attach_speech_to_interpretation_response(
        AssistantErrorResponse(
            error_code="NO_ACTIVE_STATE",
            message="Workflow has no active pending proposal or clarification.",
        ),
        tz_name=wf.timezone,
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
            turn_id=f"turn-user-{clar.turn_number + 1}",
            role="user",
            text=payload.reply_text,
        ),
    ]

    active_prop = (
        db.execute(
            select(AssistantProposal)
            .where(
                AssistantProposal.workflow_id == wf.id,
                AssistantProposal.status == AssistantProposalState.PENDING.value,
            )
            .order_by(AssistantProposal.created_at.desc())
        )
        .scalars()
        .first()
    )

    if active_prop:
        pc = active_prop.proposed_changes
        accumulated_draft = PartialDraftActivity(
            operation=SupportedOperationEnum(active_prop.operation),
            target_activity_id=active_prop.target_activity_id,
            title=pc.get("title"),
            description=pc.get("description"),
            location=pc.get("location"),
            scheduled_date=datetime.fromisoformat(pc["scheduled_date"]).date()
            if pc.get("scheduled_date")
            else None,
            scheduled_start=datetime.fromisoformat(pc["scheduled_start"])
            if pc.get("scheduled_start")
            else None,
            scheduled_end=datetime.fromisoformat(pc["scheduled_end"])
            if pc.get("scheduled_end")
            else None,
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
    # Fetch active conversation focus if present
    from app.ai.conversation_service import ConversationService

    active_conv = ConversationService.get_or_create_active_conversation(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        timezone=tz_name,
        now=now,
    )
    validated_focus = ConversationService.get_validated_focus(
        db=db,
        conversation_id=active_conv.id,
        actor_id=actor.id,
        now=now,
    )
    if (
        validated_focus
        and validated_focus.activity_id not in retrieval_result.candidate_versions
    ):
        retrieval_result.candidate_versions[validated_focus.activity_id] = (
            validated_focus.observed_version
        )

    context = InterpretationContextEnvelope(
        user_text=payload.reply_text,
        timezone=tz_name,
        request_timestamp=request_timestamp,
        candidates=retrieval_result.candidates,
        current_focus=validated_focus,
        pending_context=pending_context_str,
        original_request_text=wf.initial_text,
        accumulated_draft=accumulated_draft,
        pending_question=clar.question,
        previous_assistant_message=clar.question,
        recent_turns=recent_turns,
    )

    # 6. Invoke interpretation service
    interp_envelope = await service.interpret_text(
        context,
        user_id=str(actor.id),
        household_id=str(household_id),
        inflight_key=f"clarify:{household_id}:{actor.id}:{payload.clarification_id}",
    )

    if not interp_envelope.is_valid or interp_envelope.outcome is None:
        db.rollback()
        return AssistantErrorResponse(
            error_code=interp_envelope.error_code or "INTERPRETATION_FAILED",
            message=interp_envelope.error_message or "AI interpretation failed.",
        )

    bound_candidate_ids: set[uuid.UUID] = set()
    for cid_str in clar.candidate_activity_ids or []:
        try:
            cid = uuid.UUID(str(cid_str))
        except ValueError:
            continue
        bound_candidate_ids.add(cid)
        if cid not in retrieval_result.candidate_versions:
            act = db.get(Activity, cid)
            if (
                act
                and act.household_id == household_id
                and ActivityService.can_view_activity(db, act, actor.id)
            ):
                retrieval_result.candidate_versions[cid] = act.version
                retrieval_result.candidates.append(
                    CandidateActivitySummary(
                        id=act.id,
                        version=act.version,
                        title=act.title,
                        status=ActivityStatusEnum(act.status),
                        scheduled_date=act.scheduled_date,
                        scheduled_start=act.scheduled_start,
                        subject_type=SubjectTypeEnum(act.subject_type),
                    )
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
        user_text=payload.reply_text,
        timezone=tz_name,
        bound_candidate_ids=bound_candidate_ids or None,
        is_clarification_reply=True,
        current_focus_id=validated_focus.activity_id if validated_focus else None,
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
        # Phase 4/5A/5B: Run pre-application environmental evaluation for create or relevant update proposals
        op_kind = getattr(persisted_response.operation, "operation", None)
        if op_kind in ("create_activity", "update_activity"):
            try:
                activity_ctx = (
                    extract_activity_context(interp_envelope.outcome)
                    if isinstance(interp_envelope.outcome, RawProposeDecision)
                    else None
                )
                with db.begin_nested():
                    u_pt, u_lbl, h_pt, h_lbl = _resolve_authorized_location_fallbacks(db, actor, household_id)
                    if op_kind == "create_activity":
                        env_eval = await evaluate_proposal_environment(
                            db,
                            outcome=persisted_response,
                            activity_context=activity_ctx,
                            household_timezone=tz_name,
                            user_device_coordinates=u_pt,
                            user_device_label=u_lbl,
                            household_coordinates=h_pt,
                            household_label=h_lbl,
                            household_id=str(household_id),
                        )
                    else:
                        env_eval = await evaluate_update_proposal_environment(
                            db,
                            op=persisted_response.operation,
                            activity_context=activity_ctx,
                            household_timezone=tz_name,
                            user_device_coordinates=u_pt,
                            user_device_label=u_lbl,
                            household_coordinates=h_pt,
                            household_label=h_lbl,
                            household_id=str(household_id),
                        )
                if env_eval.status != EvaluationStatus.NOT_NEEDED:
                    persisted_response.environmental_review = env_eval
                    if env_eval.requires_explicit_review and env_eval.official_category is not None:
                        from app.ai.speech_formatter import SpeechFormatter

                        s_title = getattr(persisted_response.operation, "title", None) or getattr(
                            persisted_response.operation, "activity_title", None
                        )
                        summary = SpeechFormatter.format_environmental_speech_summary(
                            env_eval,
                            activity_title=s_title,
                            scheduled_start=getattr(persisted_response.operation, "scheduled_start", None),
                            scheduled_date=getattr(persisted_response.operation, "scheduled_date", None),
                            tz_name=tz_name,
                        )
                        if summary:
                            persisted_response.assistant_message = f"{summary} Keep the original plan?"
            except Exception as env_exc:
                # Non-fatal: savepoint rolled back cleanly; surface truthful unavailable verdict
                logger.warning("Environmental evaluation skipped (non-fatal): %s", env_exc)
                persisted_response.environmental_review = EnvironmentalEvaluationResult(
                    status=EvaluationStatus.INVALID_OR_MISSING_DATA,
                    advice_severity=AdviceSeverity.NONE,
                    requires_explicit_review=False,
                    recommendation=(
                        "Air-quality check unavailable due to an internal configuration or data error. "
                        "Manual review is preserved without an air-quality verdict."
                    ),
                    evaluated_at=request_timestamp,
                )
        final_response = persisted_response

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
        final_response = persisted_clarify
    else:
        final_response = preview_response

    # Phase 3B.1: Record conversation turns for clarification reply
    try:
        from app.ai.conversation_service import ConversationService

        conv = ConversationService.get_or_create_active_conversation(
            db=db,
            household_id=household_id,
            actor_id=actor.id,
            timezone=tz_name,
            now=now,
        )
        ConversationService.record_turn(
            db=db,
            conversation=conv,
            role="user",
            content=payload.reply_text,
            workflow_id=wf.id,
            now=now,
        )
        asst_msg = getattr(final_response, "assistant_message", None)
        if not asst_msg:
            if isinstance(final_response, AssistantClarifyResponse):
                asst_msg = final_response.question
            else:
                asst_msg = "Updated proposal generated."

        ConversationService.record_turn(
            db=db,
            conversation=conv,
            role="assistant",
            content=asst_msg,
            workflow_id=wf.id,
            now=now,
        )
        conv.active_workflow_id = wf.id
    except Exception as e:
        logger.warning(f"Could not record clarification turns in conversation: {e}")

    final_response = attach_speech_to_interpretation_response(final_response, tz_name=tz_name)
    db.commit()
    return final_response


@router.post(
    "/proposals/{proposal_id}/apply",
    response_model=ProposalApplyResponse,
    status_code=status.HTTP_200_OK,
)
async def apply_proposal(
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


# -----------------------------------------------------------------------------
# Phase 3B.1 Conversation & Activity Focus Endpoints
# -----------------------------------------------------------------------------


@router.get(
    "/conversations/current",
    response_model=ConversationStateOut,
    status_code=status.HTTP_200_OK,
)
def get_current_conversation(
    household_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> ConversationStateOut:
    """
    Retrieves the current active conversation state for the authenticated actor
    and household, including validated activity focus and bounded recent turns.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.conversation_service import ConversationService

    conv = ConversationService.get_or_create_active_conversation(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
    )
    db.commit()
    return ConversationService.get_conversation_state(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        conversation_id=conv.id,
    )


# ---------------------------------------------------------------------------
# Conversation Session & Saving Policy Endpoints (Phase 6A.1)
# ---------------------------------------------------------------------------


@router.post(
    "/conversations/sessions",
    response_model=ConversationSessionOut,
    status_code=status.HTTP_200_OK,
)
def start_or_resume_conversation_session(
    household_id: uuid.UUID,
    payload: ConversationSessionStartPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ConversationSessionOut:
    """
    Starts a new conversation session or deliberately resumes the active
    session for the authenticated actor and household.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.conversation_service import ConversationService

    result = ConversationService.start_or_resume_session(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        timezone=payload.timezone,
        resume_existing=payload.resume_existing,
        ask_before_saving=payload.ask_before_saving,
    )
    db.commit()
    return result


@router.get(
    "/conversations/sessions/{conversation_id}",
    response_model=ConversationSessionOut,
    status_code=status.HTTP_200_OK,
)
def get_conversation_session(
    household_id: uuid.UUID,
    conversation_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> ConversationSessionOut:
    """
    Reads the current lifecycle and confirmation preference for a scoped
    conversation session.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.conversation_service import ConversationService

    result = ConversationService.get_session(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        conversation_id=conversation_id,
    )
    db.commit()
    return result


@router.patch(
    "/conversations/sessions/{conversation_id}/policy",
    response_model=ConversationSessionOut,
    status_code=status.HTTP_200_OK,
)
def update_conversation_session_policy(
    household_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: ConversationSessionPolicyUpdatePayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ConversationSessionOut:
    """
    Updates ask_before_saving on an active, non-expired conversation session.
    Changing this preference does not apply or discard any pending proposal.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.conversation_service import ConversationService

    result = ConversationService.update_session_policy(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        conversation_id=conversation_id,
        ask_before_saving=payload.ask_before_saving,
        expected_revision=payload.expected_revision,
    )
    db.commit()
    return result


@router.post(
    "/conversations/sessions/{conversation_id}/end",
    response_model=ConversationSessionOut,
    status_code=status.HTTP_200_OK,
)
def end_conversation_session(
    household_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: ConversationSessionEndPayload | None = None,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ConversationSessionOut:
    """
    Idempotently ends a conversation session without deleting saved activities
    or claiming to roll back committed changes.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.conversation_service import ConversationService

    result = ConversationService.end_session(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        conversation_id=conversation_id,
        expected_revision=payload.expected_revision if payload else None,
    )
    db.commit()
    return result


@router.post(
    "/conversations/sessions/{conversation_id}/turns",
    response_model=ConversationTurnResponse,
    status_code=status.HTTP_200_OK,
)
async def submit_finalized_conversation_turn(
    household_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: ConversationTurnRequestPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
    service: InterpretationService = Depends(get_interpretation_service),
) -> ConversationTurnResponse:
    """
    Executes a single finalized conversational turn within an authorized
    conversation session (Phase 6A.2).
    """
    actor, _ = auth
    from app.ai.turn_orchestrator import execute_finalized_turn

    result = await execute_finalized_turn(
        db=db,
        household_id=household_id,
        conversation_id=conversation_id,
        actor=actor,
        payload=payload,
        interpretation_service=service,
    )
    db.commit()
    return result


@router.post(
    "/conversations/{conversation_id}/reset",
    response_model=ConversationResetResponse,
    status_code=status.HTTP_200_OK,
)
def reset_conversation(
    household_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: ConversationResetPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ConversationResetResponse:
    """
    Explicitly resets conversation context: clears activity focus, supersedes active
    pending workflows, and marks the conversation reset.
    Zero domain activity mutations; preserves all committed activity records and applied
    proposal recovery records.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.conversation_service import ConversationService

    result = ConversationService.reset_conversation(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        conversation_id=conversation_id,
        expected_revision=payload.expected_revision,
        reason=payload.reason,
    )
    db.commit()
    return result


@router.post(
    "/conversations/{conversation_id}/focus",
    response_model=ConversationStateOut,
    status_code=status.HTTP_200_OK,
)
def set_explicit_conversation_focus(
    household_id: uuid.UUID,
    conversation_id: uuid.UUID,
    payload: ConversationFocusSelectPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ConversationStateOut:
    """
    Explicitly selects an authorized activity as focus for the conversation.
    Focus is a hint aiding interpretation, never authorization or permission.
    """
    actor, _ = auth
    ActivityService.verify_active_membership(db, household_id, actor.id)

    from app.ai.conversation_service import ConversationService
    from app.ai.models import Conversation, FocusSourceEnum
    from app.modules.planner.models import Activity

    conv = db.get(Conversation, conversation_id)
    if not conv or conv.household_id != household_id or conv.actor_user_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found or access denied.",
        )

    if conv.revision != payload.expected_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Conversation revision conflict (expected {payload.expected_revision}, current is {conv.revision}).",
        )

    act = db.get(Activity, payload.activity_id)
    if (
        not act
        or act.household_id != household_id
        or act.status == ActivityStatusEnum.CANCELLED.value
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Activity not found or is cancelled.",
        )

    if not ActivityService.can_view_activity(db, act, actor.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Activity not found or access denied.",
        )

    ConversationService.set_activity_focus(
        db=db,
        conversation=conv,
        activity=act,
        focus_source=FocusSourceEnum.EXPLICIT_SELECTION,
    )
    db.commit()

    return ConversationService.get_conversation_state(
        db=db,
        household_id=household_id,
        actor_id=actor.id,
        conversation_id=conv.id,
    )


# ---------------------------------------------------------------------------
# Speech Transcription Endpoint (Phase 4A.2)
# ---------------------------------------------------------------------------

_voice_service: VoiceTranscriptionService | None = None


def get_voice_service() -> VoiceTranscriptionService:
    global _voice_service
    if _voice_service is None:
        from app.ai.voice_service import VoiceTranscriptionService

        _voice_service = VoiceTranscriptionService()
    return _voice_service


@router.post(
    "/transcribe",
    response_model=TranscriptResult,
    status_code=status.HTTP_200_OK,
)
async def transcribe_audio(
    household_id: uuid.UUID,
    file: UploadFile = File(...),
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
    voice_service: VoiceTranscriptionService = Depends(get_voice_service),
) -> TranscriptResult:
    """
    Transcribe a single bounded audio upload using the local speech-to-text service.

    Guarantees:
    - Authenticated session required.
    - CSRF and origin validation required.
    - Active household membership required.
    - One bounded audio upload (size and duration capped).
    - Temporary files strictly isolated and cleaned up.
    - Does NOT mutate or persist activities, conversation turns, or proposals.
    """
    actor, _ = auth

    # 1. Authorize active household membership
    ActivityService.verify_active_membership(db, household_id, actor.id)

    # 2. Correlate request
    request_id = uuid.uuid4().hex

    try:
        # Pass underlying spooled binary file to service
        result = await voice_service.transcribe_audio_stream(
            file_obj=file.file,
            declared_content_type=file.content_type,
            request_id=request_id,
        )
        return result
    except AudioPayloadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={"code": exc.code, "message": exc.message},
        )
    except AudioDurationExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": exc.code, "message": exc.message},
        )
    except UnsupportedAudioFormatError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"code": exc.code, "message": exc.message},
        )
    except AudioCorruptError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": exc.code, "message": exc.message},
        )
    except AudioConversionTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"code": exc.code, "message": exc.message},
        )
    except SpeechProviderBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": exc.code, "message": exc.message},
        )
    except SpeechProviderTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"code": exc.code, "message": exc.message},
        )
    except SpeechProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": exc.code, "message": exc.message},
        )
    except SpeechProviderResponseError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": exc.code, "message": exc.message},
        )
    finally:
        # Guarantee closure and cleanup of Starlette UploadFile / SpooledTemporaryFile
        try:
            await file.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Speech Synthesis (TTS) Endpoint (Phase 5A.3)
# ---------------------------------------------------------------------------

_kokoro_adapter: KokoroAdapter | None = None


def get_kokoro_adapter() -> KokoroAdapter:
    global _kokoro_adapter
    if _kokoro_adapter is None:
        from app.ai.kokoro_adapter import KokoroAdapter

        _kokoro_adapter = KokoroAdapter()
    return _kokoro_adapter


@router.post(
    "/synthesize-speech",
    responses={
        200: {"content": {"audio/wav": {}}},
        400: {"description": "Invalid input text, voice, or bounds."},
        401: {"description": "Unauthorized session."},
        403: {"description": "Forbidden or not a household member."},
        502: {"description": "Bad gateway or corrupt audio from Kokoro provider."},
        503: {"description": "Kokoro TTS service is disabled, unavailable, or busy."},
        504: {"description": "Kokoro synthesis request timed out."},
    },
    status_code=status.HTTP_200_OK,
)
async def synthesize_speech(
    household_id: uuid.UUID,
    payload: SpeechSynthesisRequestPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
    adapter: KokoroAdapter = Depends(get_kokoro_adapter),
) -> Response:
    """
    Synthesize caller-supplied text into audio/wav using private Kokoro TTS service.

    Guarantees:
    - Authenticated session required.
    - CSRF and origin validation required.
    - Active household membership required.
    - Bounded input text and validated parameters.
    - Returns mono 16-bit PCM WAV at 24 kHz with Cache-Control: no-store.
    - Safe metadata headers only: X-Request-Id, X-Audio-Duration, X-Sample-Rate.
    - Does NOT mutate or persist activities, conversation turns, or proposals.
    - Does NOT certify caller text as authoritative assistant response.
    """
    actor, _ = auth

    # 1. Authorize active household membership
    ActivityService.verify_active_membership(db, household_id, actor.id)

    # 2. Correlate request
    request_id = f"bw-tts-{uuid.uuid4().hex[:12]}"

    try:
        wav_bytes, duration_sec, sample_rate = await adapter.synthesize_text(
            text=payload.text,
            voice=payload.voice,
            speed=payload.speed,
            request_id=request_id,
        )
    except TTSProviderDisabledError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": exc.code, "message": exc.message},
        )
    except TTSProviderUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": exc.code, "message": exc.message},
        )
    except TTSProviderBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": exc.code, "message": exc.message},
        )
    except TTSProviderTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"code": exc.code, "message": exc.message},
        )
    except TTSProviderResponseError as exc:
        if exc.code == "INVALID_TTS_PARAMETERS":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": exc.code, "message": exc.message},
            )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": exc.code, "message": exc.message},
        )

    headers = {
        "Content-Type": "audio/wav",
        "Cache-Control": "no-store, no-cache, must-revalidate, private",
        "X-Request-Id": request_id,
        "X-Audio-Duration": f"{duration_sec:.2f}",
        "X-Sample-Rate": str(sample_rate),
    }

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers=headers,
    )

