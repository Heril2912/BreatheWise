"""
Finalized Conversational Turn Orchestrator (Phase 6A.2).

Routes finalized text turns within an authorized conversation session through:
- Idempotency check (client turn_id)
- Active workflow routing (clarification reply, proposal confirm/reject, or interpretation)
- Deterministic action policy evaluation
- Automatic proposal application when ask_before_saving is OFF
- Factual display and speakable response generation
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings

logger = logging.getLogger(__name__)

from app.ai.action_policy import (
    ConversationActionDecision,
    evaluate_conversation_action_policy,
)
from app.ai.conversation_service import ConversationService
from app.ai.models import (
    AssistantClarification,
    AssistantClarificationState,
    AssistantProposal,
    AssistantProposalState,
    AssistantWorkflow,
    AssistantWorkflowState,
    Conversation,
    ConversationState,
    ConversationTurn,
    utc_now,
)
from app.ai.schemas import (
    AssistantClarifyResponse,
    AssistantErrorResponse,
    AssistantInterpretationResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    ClarificationReplyPayload,
    ConversationTurnRequestPayload,
    ConversationTurnResponse,
    InterpretationRequestPayload,
)
from app.ai.service import InterpretationService
from app.ai.speech_formatter import (
    SpeechFormatter,
    sanitize_speech_text,
    truncate_safely,
)
from app.ai.workflow_service import WorkflowService, ensure_utc
from app.modules.identity.models import User
from app.modules.planner.service import ActivityService

_CONFIRM_CORE = (
    r"(?:yes|yeah|yep|yup|sure|ok|okay|confirm|save|save that|save it|"
    r"yes,?\s+save that|yes,?\s+save it|yes,?\s+please(?:\s+save(?:\s+(?:it|that))?)?|"
    r"yes,?\s+go ahead|yes,?\s+do it|yes,?\s+confirm|go ahead|do it|"
    r"please save(?:\s+(?:it|that))?|confirm(?:\s*(?:&|and)\s*save)?|looks good|sounds good)"
)
_CONFIRM_RE = re.compile(
    rf"^(?:{_CONFIRM_CORE}|done)\.?$",
    re.IGNORECASE,
)
_NO_PENDING_CONFIRM_RE = re.compile(
    rf"^{_CONFIRM_CORE}\.?$",
    re.IGNORECASE,
)
_UNCERTAIN_CONFIRM_RE = re.compile(
    r"^(yes|yeah|yep|sure|ok|okay|confirm|save)\?$",
    re.IGNORECASE,
)
_REJECT_RE = re.compile(
    r"^(no|nope|nah|discard|discard that|no,?\s+discard that|cancel|cancel that|never mind|nevermind|don't save|do not save|don't save it|do not save it|not now|don't do it|do not do it|don't do it yet|leave it|skip|skip that)\.?$",
    re.IGNORECASE,
)

_META_EXPLANATION_RE = re.compile(
    r"(^\s*the user['’]?s\b|\bclarification is required\b|\bis ambiguous\b)",
    re.IGNORECASE,
)

_UNRESOLVED_FIELD_QUESTIONS: dict[str, str] = {
    "target_activity_id": "Which activity did you mean?",
    "scheduled_date": "Which day would you like that for?",
    "scheduled_start": "What time would you like that for?",
    "time_of_day": "Did you mean morning or evening?",
    "title": "What should I call this activity?",
    "operation": "Would you like to add, update, or cancel an activity?",
}


def _select_direct_clarification_question(outcome: AssistantClarifyResponse) -> str:
    """
    Returns a direct, user-facing clarification question, preferring `outcome.question`
    over `outcome.assistant_message` and falling back to a concise deterministic
    missing-field question if the model emitted third-person meta-analysis.
    """
    candidate = (outcome.question or "").strip()
    if candidate and not _META_EXPLANATION_RE.search(candidate) and len(candidate) <= 220:
        return candidate

    for field in outcome.unresolved_fields:
        if field in _UNRESOLVED_FIELD_QUESTIONS:
            return _UNRESOLVED_FIELD_QUESTIONS[field]

    return "Could you clarify which activity or schedule you'd like?"


def _extract_title_and_op(
    outcome: AssistantProposeResponse | None,
    prop: AssistantProposal | None = None,
) -> tuple[str | None, str | None]:
    if outcome is not None:
        raw_op_val = outcome.operation.operation
        op_val = raw_op_val.value if hasattr(raw_op_val, "value") else str(raw_op_val)
        title = getattr(outcome.operation, "title", None) or getattr(
            outcome.operation, "activity_title", None
        )
        if not title:
            proposed = getattr(outcome.operation, "proposed_changes", None)
            before = getattr(outcome.operation, "before_state", None)
            if isinstance(proposed, dict) and proposed.get("title"):
                title = str(proposed["title"])
            elif isinstance(before, dict) and before.get("title"):
                title = str(before["title"])
        return title, op_val
    if prop is not None:
        changes = prop.proposed_changes or {}
        before = prop.before_state or {}
        title = (
            (changes.get("title") if isinstance(changes, dict) else None)
            or (before.get("title") if isinstance(before, dict) else None)
        )
        return title, prop.operation
    return None, None


def _find_idempotent_turn(
    db: Session,
    conversation_id: uuid.UUID,
    turn_id: str,
    text: str,
) -> ConversationTurnResponse | None:
    turns = db.execute(
        select(ConversationTurn)
        .where(
            ConversationTurn.conversation_id == conversation_id,
            ConversationTurn.role == "user",
        )
        .order_by(ConversationTurn.sequence_number.desc())
    ).scalars().all()

    for t in turns:
        meta = t.turn_metadata or {}
        if meta.get("client_turn_id") == turn_id:
            if t.content != text:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Turn identifier already used with different input.",
                )
            completed = meta.get("completed_response")
            if completed:
                return ConversationTurnResponse.model_validate(completed)
    return None


def _record_turn_pair(
    db: Session,
    conv: Conversation,
    turn_id: str,
    user_text: str,
    response: ConversationTurnResponse,
    workflow_id: uuid.UUID | None,
) -> None:
    last_seq = (
        db.execute(
            select(ConversationTurn.sequence_number)
            .where(ConversationTurn.conversation_id == conv.id)
            .order_by(ConversationTurn.sequence_number.desc())
            .limit(1)
        )
        .scalars()
        .first()
        or 0
    )
    user_turn = ConversationTurn(
        conversation_id=conv.id,
        workflow_id=workflow_id,
        sequence_number=last_seq + 1,
        role="user",
        content=user_text,
        turn_metadata={
            "client_turn_id": turn_id,
            "completed_response": response.model_dump(mode="json"),
        },
    )
    assistant_turn = ConversationTurn(
        conversation_id=conv.id,
        workflow_id=workflow_id,
        sequence_number=last_seq + 2,
        role="assistant",
        content=response.display_text,
        turn_metadata={"client_turn_id": turn_id},
    )
    db.add(user_turn)
    db.add(assistant_turn)
    if response.result_kind in ("awaiting_confirmation", "clarify") and workflow_id is not None:
        conv.active_workflow_id = workflow_id
    elif response.result_kind in ("applied", "rejected"):
        conv.active_workflow_id = None
    now = utc_now()
    conv.last_interaction_at = now
    conv.expires_at = now + timedelta(seconds=settings.ASSISTANT_CONVERSATION_EXPIRY_SECONDS)
    db.flush()


async def execute_finalized_turn(
    *,
    db: Session,
    household_id: uuid.UUID,
    conversation_id: uuid.UUID,
    actor: User,
    payload: ConversationTurnRequestPayload,
    interpretation_service: InterpretationService,
) -> ConversationTurnResponse:
    ActivityService.verify_active_membership(db, household_id, actor.id)

    conv = ConversationService._get_scoped_conversation_or_404(
        db, household_id, actor.id, conversation_id
    )

    # 1. Idempotency check before any revision/model work
    existing = _find_idempotent_turn(db, conv.id, payload.turn_id, payload.text)
    if existing is not None:
        return existing

    # 2. Lifecycle & revision validation
    now = utc_now()
    if conv.status == ConversationState.ACTIVE.value:
        exp = ensure_utc(conv.expires_at)
        if exp and exp <= now:
            conv.status = ConversationState.EXPIRED.value
            conv.updated_at = now
            db.flush()

    if conv.status != ConversationState.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot execute turn on a {conv.status} conversation session.",
        )

    if conv.revision != payload.expected_revision:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Conversation revision conflict (expected {payload.expected_revision}, "
                f"current is {conv.revision})."
            ),
        )

    tz_name = payload.timezone
    if not tz_name:
        if conv.timezone and conv.timezone != "UTC":
            tz_name = conv.timezone
        else:
            from app.modules.households.models import Household

            hh_tz = db.execute(
                select(Household.timezone).where(Household.id == household_id)
            ).scalar_one_or_none()
            tz_name = hh_tz or conv.timezone or "UTC"

    # 3. Check active workflow for confirmation/rejection or clarification routing
    active_wf: AssistantWorkflow | None = None
    pending_prop: AssistantProposal | None = None
    if conv.active_workflow_id:
        active_wf = db.get(AssistantWorkflow, conv.active_workflow_id)
        if active_wf and active_wf.status == AssistantWorkflowState.PENDING_PROPOSAL.value:
            pending_prop = (
                db.execute(
                    select(AssistantProposal)
                    .where(
                        AssistantProposal.workflow_id == active_wf.id,
                        AssistantProposal.status == AssistantProposalState.PENDING.value,
                    )
                    .order_by(AssistantProposal.created_at.desc())
                )
                .scalars()
                .first()
            )

    # 3a. Direct confirmation / rejection of exact pending proposal
    if active_wf and pending_prop:
        normalized = payload.text.strip()
        if _UNCERTAIN_CONFIRM_RE.match(normalized):
            msg = "Would you like me to save this change, or discard it?"
            resp = ConversationTurnResponse(
                result_kind="clarify",
                conversation_id=conv.id,
                turn_id=payload.turn_id,
                revision=conv.revision,
                ask_before_saving=conv.ask_before_saving,
                display_text=msg,
                speakable_text=msg,
                workflow_id=active_wf.id,
                workflow_revision=active_wf.revision,
                proposal_id=pending_prop.id,
            )
            _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, active_wf.id)
            return resp

        if _CONFIRM_RE.match(normalized):
            apply_res = WorkflowService.apply_proposal(
                db=db,
                household_id=household_id,
                proposal_id=pending_prop.id,
                actor=actor,
                expected_revision=active_wf.revision,
            )
            title, op_name = _extract_title_and_op(None, pending_prop)
            speech = SpeechFormatter.format_apply_outcome(
                apply_res, activity_title=title, operation=op_name
            )
            resp = ConversationTurnResponse(
                result_kind="applied",
                conversation_id=conv.id,
                turn_id=payload.turn_id,
                revision=conv.revision,
                ask_before_saving=conv.ask_before_saving,
                display_text=speech.text,
                speakable_text=speech.text,
                workflow_id=active_wf.id,
                workflow_revision=active_wf.revision,
                proposal_id=pending_prop.id,
                applied_activity_id=apply_res.activity_id,
                apply_result=apply_res,
            )
            _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, active_wf.id)
            return resp

        if _REJECT_RE.match(normalized):
            rej_res = WorkflowService.reject_proposal(
                db=db,
                household_id=household_id,
                proposal_id=pending_prop.id,
                actor=actor,
                expected_revision=active_wf.revision,
                reason="Rejected in conversation",
            )
            speech = SpeechFormatter.format_reject_outcome(rej_res)
            resp = ConversationTurnResponse(
                result_kind="rejected",
                conversation_id=conv.id,
                turn_id=payload.turn_id,
                revision=conv.revision,
                ask_before_saving=conv.ask_before_saving,
                display_text=rej_res.message,
                speakable_text=speech.text,
                workflow_id=active_wf.id,
                workflow_revision=getattr(rej_res, "workflow_revision", active_wf.revision),
                proposal_id=pending_prop.id,
            )
            _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, active_wf.id)
            return resp

    # 3b. Route to clarification reply or new interpretation (no DB lock held across inference)
    from app.ai.router import interpret_user_request, reply_to_clarification

    pending_clar: AssistantClarification | None = None
    if active_wf and active_wf.status == AssistantWorkflowState.PENDING_CLARIFICATION.value:
        pending_clar = (
            db.execute(
                select(AssistantClarification)
                .where(
                    AssistantClarification.workflow_id == active_wf.id,
                    AssistantClarification.status == AssistantClarificationState.PENDING.value,
                )
                .order_by(AssistantClarification.turn_number.desc())
            )
            .scalars()
            .first()
        )

    if active_wf and pending_clar:
        outcome: AssistantInterpretationResponse = await reply_to_clarification(
            household_id=household_id,
            payload=ClarificationReplyPayload(
                workflow_id=active_wf.id,
                clarification_id=pending_clar.id,
                reply_text=payload.text,
                expected_revision=active_wf.revision,
            ),
            auth=(actor, None),  # type: ignore[arg-type]
            _=None,
            db=db,
            service=interpretation_service,
        )
    else:
        if not pending_prop and _NO_PENDING_CONFIRM_RE.match(payload.text.strip()):
            msg = "There's nothing waiting to be saved right now. Tell me what you'd like to plan or change."
            resp = ConversationTurnResponse(
                result_kind="no_action",
                conversation_id=conv.id,
                turn_id=payload.turn_id,
                revision=conv.revision,
                ask_before_saving=conv.ask_before_saving,
                display_text=msg,
                speakable_text=msg,
            )
            _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, None)
            return resp

        outcome = await interpret_user_request(
            household_id=household_id,
            payload=InterpretationRequestPayload(
                text=payload.text,
                timezone=tz_name,
                submission_key=payload.turn_id,
            ),
            auth=(actor, None),  # type: ignore[arg-type]
            _=None,
            db=db,
            service=interpretation_service,
        )

    # Supersede the previous pending proposal if the user revised it (e.g. "Yes, but make it 8 AM")
    if (
        active_wf
        and pending_prop
        and isinstance(outcome, AssistantProposeResponse)
        and outcome.proposal_id != pending_prop.id
    ):
        WorkflowService.reject_proposal(
            db=db,
            household_id=household_id,
            proposal_id=pending_prop.id,
            actor=actor,
            expected_revision=active_wf.revision,
            reason="Superseded by revised proposal in conversation",
        )

    # 4. Re-read session state immediately before policy/application
    db.refresh(conv)
    policy = evaluate_conversation_action_policy(
        outcome=outcome,
        conversation_status=conv.status,
        ask_before_saving=conv.ask_before_saving,
        policy_revision=conv.revision,
        expected_policy_revision=payload.expected_revision,
        require_environmental_review=bool(
            getattr(getattr(outcome, "environmental_review", None), "requires_explicit_review", False)
        ),
    )

    if policy.decision == ConversationActionDecision.ELIGIBLE_FOR_AUTO_APPLY and isinstance(
        outcome, AssistantProposeResponse
    ):
        apply_res = WorkflowService.apply_proposal(
            db=db,
            household_id=household_id,
            proposal_id=outcome.proposal_id,
            actor=actor,
            expected_revision=outcome.workflow_revision,
        )
        title, op_name = _extract_title_and_op(outcome)
        if op_name == "cancel_activity" or (
            op_name == "update_activity"
            and getattr(getattr(outcome, "operation", None), "proposed_changes", None)
            and outcome.operation.proposed_changes.get("status") == "cancelled"
        ):
            op_name = "cancel"
        speech = SpeechFormatter.format_apply_outcome(
            apply_res,
            activity_title=title,
            operation=op_name,
            env_review=getattr(outcome, "environmental_review", None),
            tz_name=conv.timezone,
        )
        resp = ConversationTurnResponse(
            result_kind="applied",
            conversation_id=conv.id,
            turn_id=payload.turn_id,
            revision=conv.revision,
            ask_before_saving=conv.ask_before_saving,
            display_text=speech.text,
            speakable_text=speech.text,
            workflow_id=outcome.workflow_id,
            workflow_revision=outcome.workflow_revision,
            proposal_id=outcome.proposal_id,
            applied_activity_id=apply_res.activity_id,
            apply_result=apply_res,
            interpretation_result=outcome,
        )
        _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, outcome.workflow_id)
        return resp

    if policy.decision == ConversationActionDecision.AWAIT_CONFIRMATION and isinstance(
        outcome, AssistantProposeResponse
    ):
        display = outcome.assistant_message or "I have prepared this change. Shall I save it?"
        speakable = (
            outcome.speech.text
            if outcome.speech
            else truncate_safely(sanitize_speech_text(display))
        )
        if settings.AQI_DIAGNOSTIC_LOGS:
            logger.info(
                "AQI_SPEECH_COMPOSED turn_id=%s kind=awaiting_confirmation text=%r",
                payload.turn_id,
                speakable,
            )
        resp = ConversationTurnResponse(
            result_kind="awaiting_confirmation",
            conversation_id=conv.id,
            turn_id=payload.turn_id,
            revision=conv.revision,
            ask_before_saving=conv.ask_before_saving,
            display_text=display,
            speakable_text=speakable,
            workflow_id=outcome.workflow_id,
            workflow_revision=outcome.workflow_revision,
            proposal_id=outcome.proposal_id,
            interpretation_result=outcome,
        )
        _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, outcome.workflow_id)
        return resp

    if policy.decision == ConversationActionDecision.ASK_FOR_CLARIFICATION and isinstance(
        outcome, AssistantClarifyResponse
    ):
        display = _select_direct_clarification_question(outcome)
        speakable = truncate_safely(sanitize_speech_text(display))
        resp = ConversationTurnResponse(
            result_kind="clarify",
            conversation_id=conv.id,
            turn_id=payload.turn_id,
            revision=conv.revision,
            ask_before_saving=conv.ask_before_saving,
            display_text=display,
            speakable_text=speakable,
            workflow_id=outcome.workflow_id,
            workflow_revision=outcome.workflow_revision,
            clarification_id=outcome.clarification_id,
            interpretation_result=outcome,
        )
        _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, outcome.workflow_id)
        return resp

    if policy.decision == ConversationActionDecision.ANSWER_WITHOUT_MUTATION and isinstance(
        outcome, AssistantQueryResponse
    ):
        display = outcome.assistant_message or f"Found {outcome.total_matches} matching activities."
        speakable = (
            outcome.speech.text
            if outcome.speech
            else truncate_safely(sanitize_speech_text(display))
        )
        if settings.AQI_DIAGNOSTIC_LOGS:
            logger.info(
                "AQI_SPEECH_COMPOSED turn_id=%s kind=awaiting_confirmation text=%r",
                payload.turn_id,
                speakable,
            )
        resp = ConversationTurnResponse(
            result_kind="query_result",
            conversation_id=conv.id,
            turn_id=payload.turn_id,
            revision=conv.revision,
            ask_before_saving=conv.ask_before_saving,
            display_text=display,
            speakable_text=speakable,
            interpretation_result=outcome,
        )
        _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, None)
        return resp

    if policy.decision == ConversationActionDecision.NO_ACTION and isinstance(
        outcome, AssistantNoActionResponse
    ):
        raw_display = (outcome.assistant_message or "").strip()
        if (
            not raw_display
            or _META_EXPLANATION_RE.search(raw_display)
            or re.match(r"^(?:the\s+)?user\b", raw_display, re.IGNORECASE)
            or "assistant_message" in raw_display.lower()
            or "as per protocol" in raw_display.lower()
        ):
            display = "Hello! I'm here to help with your activities—just let me know what you'd like to schedule or update."
        else:
            display = raw_display
        speakable = (
            outcome.speech.text
            if outcome.speech
            else truncate_safely(sanitize_speech_text(display))
        )
        if settings.AQI_DIAGNOSTIC_LOGS:
            logger.info(
                "AQI_SPEECH_COMPOSED turn_id=%s kind=awaiting_confirmation text=%r",
                payload.turn_id,
                speakable,
            )
        resp = ConversationTurnResponse(
            result_kind="no_action",
            conversation_id=conv.id,
            turn_id=payload.turn_id,
            revision=conv.revision,
            ask_before_saving=conv.ask_before_saving,
            display_text=display,
            speakable_text=speakable,
            interpretation_result=outcome,
        )
        _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, None)
        return resp

    raw_err_msg = (
        outcome.message
        if isinstance(outcome, AssistantErrorResponse)
        else policy.reason
    )
    err_code = (
        outcome.error_code
        if isinstance(outcome, AssistantErrorResponse)
        else "policy_rejected_or_conflict"
    )
    if (
        "validation error" in raw_err_msg.lower()
        or "pydantic" in raw_err_msg.lower()
        or "model output violated" in raw_err_msg.lower()
        or "schema contract" in raw_err_msg.lower()
        or "string_too_long" in raw_err_msg.lower()
    ):
        err_msg = "I couldn't process that request cleanly. Could you rephrase it?"
    else:
        err_msg = raw_err_msg

    resp = ConversationTurnResponse(
        result_kind="error",
        conversation_id=conv.id,
        turn_id=payload.turn_id,
        revision=conv.revision,
        ask_before_saving=conv.ask_before_saving,
        display_text=err_msg,
        speakable_text=truncate_safely(sanitize_speech_text(err_msg)),
        error_code=err_code,
        interpretation_result=outcome,
    )
    _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, None)
    return resp
