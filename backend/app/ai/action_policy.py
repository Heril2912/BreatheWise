"""
Deterministic Conversation Action Policy (Phase 6A.1).

Evaluates backend-validated interpretation/workflow outcomes against the
conversation session's lifecycle and `ask_before_saving` preference.
Never trusts LLM-generated confidence or safety flags as authorization.
"""

from __future__ import annotations

import uuid
from enum import Enum

from pydantic import BaseModel, ConfigDict

from app.ai.models import ConversationState
from app.ai.schemas import (
    AssistantClarifyResponse,
    AssistantEnvironmentalReadResponse,
    AssistantErrorResponse,
    AssistantInterpretationResponse,
    AssistantNoActionResponse,
    AssistantProposeResponse,
    AssistantQueryResponse,
    ProposalPreviewResult,
)


class ConversationActionDecision(str, Enum):
    ANSWER_WITHOUT_MUTATION = "answer_without_mutation"
    ASK_FOR_CLARIFICATION = "ask_for_clarification"
    AWAIT_CONFIRMATION = "await_confirmation"
    ELIGIBLE_FOR_AUTO_APPLY = "eligible_for_auto_apply"
    NO_ACTION = "no_action"
    REJECTED_OR_CONFLICT = "rejected_or_conflict"


class ActionPolicyResult(BaseModel):
    """
    Deterministic policy result for a single conversational turn outcome.
    `ELIGIBLE_FOR_AUTO_APPLY` is a policy decision only; it does not apply
    the proposal or imply a successful save.
    """

    model_config = ConfigDict(extra="forbid")
    decision: ConversationActionDecision
    requires_confirmation: bool
    auto_apply_eligible: bool
    reason: str
    proposal_id: uuid.UUID | None = None
    workflow_id: uuid.UUID | None = None
    workflow_revision: int | None = None
    policy_revision: int
    ask_before_saving: bool


def evaluate_conversation_action_policy(
    *,
    outcome: AssistantInterpretationResponse,
    conversation_status: str,
    ask_before_saving: bool,
    policy_revision: int,
    expected_policy_revision: int | None = None,
    require_environmental_review: bool = False,
) -> ActionPolicyResult:
    """
    Deterministically maps a backend-validated workflow outcome and current
    session policy to an action decision.
    """
    if conversation_status != ConversationState.ACTIVE.value:
        return ActionPolicyResult(
            decision=ConversationActionDecision.REJECTED_OR_CONFLICT,
            requires_confirmation=False,
            auto_apply_eligible=False,
            reason=f"Conversation session is {conversation_status} and cannot execute actions.",
            policy_revision=policy_revision,
            ask_before_saving=ask_before_saving,
        )

    if expected_policy_revision is not None and expected_policy_revision != policy_revision:
        return ActionPolicyResult(
            decision=ConversationActionDecision.REJECTED_OR_CONFLICT,
            requires_confirmation=False,
            auto_apply_eligible=False,
            reason=(
                f"Policy revision mismatch (expected {expected_policy_revision}, "
                f"current is {policy_revision}); reconciliation required."
            ),
            policy_revision=policy_revision,
            ask_before_saving=ask_before_saving,
        )

    if isinstance(outcome, (AssistantQueryResponse, AssistantEnvironmentalReadResponse)):
        return ActionPolicyResult(
            decision=ConversationActionDecision.ANSWER_WITHOUT_MUTATION,
            requires_confirmation=False,
            auto_apply_eligible=False,
            reason="Read-only query answered without mutation.",
            policy_revision=policy_revision,
            ask_before_saving=ask_before_saving,
        )

    if isinstance(outcome, AssistantClarifyResponse):
        return ActionPolicyResult(
            decision=ConversationActionDecision.ASK_FOR_CLARIFICATION,
            requires_confirmation=False,
            auto_apply_eligible=False,
            reason="Required details or target resolution missing; clarification required.",
            workflow_id=outcome.workflow_id,
            workflow_revision=outcome.workflow_revision,
            policy_revision=policy_revision,
            ask_before_saving=ask_before_saving,
        )

    if isinstance(outcome, AssistantNoActionResponse):
        return ActionPolicyResult(
            decision=ConversationActionDecision.NO_ACTION,
            requires_confirmation=False,
            auto_apply_eligible=False,
            reason=outcome.reason,
            policy_revision=policy_revision,
            ask_before_saving=ask_before_saving,
        )

    if isinstance(outcome, AssistantErrorResponse):
        return ActionPolicyResult(
            decision=ConversationActionDecision.REJECTED_OR_CONFLICT,
            requires_confirmation=False,
            auto_apply_eligible=False,
            reason=outcome.message,
            policy_revision=policy_revision,
            ask_before_saving=ask_before_saving,
        )

    if isinstance(outcome, (AssistantProposeResponse, ProposalPreviewResult)):
        proposal_id = outcome.proposal_id if isinstance(outcome, AssistantProposeResponse) else None
        workflow_id = outcome.workflow_id if isinstance(outcome, AssistantProposeResponse) else None
        workflow_revision = (
            outcome.workflow_revision if isinstance(outcome, AssistantProposeResponse) else None
        )

        if ask_before_saving:
            return ActionPolicyResult(
                decision=ConversationActionDecision.AWAIT_CONFIRMATION,
                requires_confirmation=True,
                auto_apply_eligible=False,
                reason="ask_before_saving is ON; explicit confirmation of the pending proposal is required.",
                proposal_id=proposal_id,
                workflow_id=workflow_id,
                workflow_revision=workflow_revision,
                policy_revision=policy_revision,
                ask_before_saving=ask_before_saving,
            )

        return ActionPolicyResult(
            decision=ConversationActionDecision.ELIGIBLE_FOR_AUTO_APPLY,
            requires_confirmation=False,
            auto_apply_eligible=True,
            reason="ask_before_saving is OFF; validated proposal is eligible for automatic application.",
            proposal_id=proposal_id,
            workflow_id=workflow_id,
            workflow_revision=workflow_revision,
            policy_revision=policy_revision,
            ask_before_saving=ask_before_saving,
        )

    return ActionPolicyResult(
        decision=ConversationActionDecision.REJECTED_OR_CONFLICT,
        requires_confirmation=False,
        auto_apply_eligible=False,
        reason="Unsupported or unrecognized workflow outcome.",
        policy_revision=policy_revision,
        ask_before_saving=ask_before_saving,
    )
