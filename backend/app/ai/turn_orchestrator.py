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

import re
import uuid
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.action_policy import (
    ConversationActionDecision,
    evaluate_conversation_action_policy,
)
from app.ai.conversation_service import ConversationService
from app.ai.models import (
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
    ProposalApplyResponse,
)
from app.ai.service import InterpretationService
from app.ai.speech_formatter import SpeechFormatter, sanitize_speech_text, truncate_safely
from app.ai.workflow_service import WorkflowService, ensure_utc
from app.modules.identity.models import User
from app.modules.planner.service import ActivityService

_CONFIRM_RE = re.compile(
    r"^(yes|yeah|yep|yup|sure|ok|okay|confirm|save|save that|yes,?\s+save that|go ahead|do it|please save)\.?$",
    re.IGNORECASE,
)
_REJECT_RE = re.compile(
    r"^(no|nope|nah|discard|discard that|no,?\s+discard that|cancel|cancel that|never mind|nevermind|don't save|do not save)\.?$",
    re.IGNORECASE,
)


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
    conv.last_interaction_at = utc_now()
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

    tz_name = payload.timezone or conv.timezone or "UTC"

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
        if _CONFIRM_RE.match(normalized):
            apply_res = WorkflowService.apply_proposal(
                db=db,
                household_id=household_id,
                proposal_id=pending_prop.id,
                actor=actor,
                expected_revision=active_wf.revision,
            )
            speech = SpeechFormatter.format_apply_outcome(apply_res)
            resp = ConversationTurnResponse(
                result_kind="applied",
                conversation_id=conv.id,
                turn_id=payload.turn_id,
                revision=conv.revision,
                ask_before_saving=conv.ask_before_saving,
                display_text=apply_res.message or speech.text,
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
                workflow_revision=rej_res.workflow_revision,
                proposal_id=pending_prop.id,
            )
            _record_turn_pair(db, conv, payload.turn_id, payload.text, resp, active_wf.id)
            return resp

    # 3b. Route to clarification reply or new interpretation (no DB lock held across inference)
    from app.ai.router import interpret_user_request, reply_to_clarification

    if active_wf and active_wf.status == AssistantWorkflowState.PENDING_CLARIFICATION.value:
        outcome: AssistantInterpretationResponse = await reply_to_clarification(
            household_id=household_id,
            workflow_id=active_wf.id,
            payload=ClarificationReplyPayload(
                reply_text=payload.text,
                expected_revision=active_wf.revision,
            ),
            auth=(actor, None),  # type: ignore[arg-type]
            _=None,
            db=db,
            service=interpretation_service,
        )
    else:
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

    # 4. Re-read session state immediately before policy/application
    db.refresh(conv)
    policy = evaluate_conversation_action_policy(
        outcome=outcome,
        conversation_status=conv.status,
        ask_before_saving=conv.ask_before_saving,
        policy_revision=conv.revision,
        expected_policy_revision=payload.expected_revision,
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
        speech = SpeechFormatter.format_apply_outcome(apply_res)
        resp = ConversationTurnResponse(
            result_kind="applied",
            conversation_id=conv.id,
            turn_id=payload.turn_id,
            revision=conv.revision,
            ask_before_saving=conv.ask_before_saving,
            display_text=apply_res.message or speech.text,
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
        display = outcome.assistant_message or outcome.question
        speakable = (
            outcome.speech.text
            if outcome.speech
            else truncate_safely(sanitize_speech_text(display))
        )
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
        display = outcome.assistant_message or outcome.reason
        speakable = (
            outcome.speech.text
            if outcome.speech
            else truncate_safely(sanitize_speech_text(display))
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

    err_msg = (
        outcome.message
        if isinstance(outcome, AssistantErrorResponse)
        else policy.reason
    )
    err_code = (
        outcome.error_code
        if isinstance(outcome, AssistantErrorResponse)
        else "policy_rejected_or_conflict"
    )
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
