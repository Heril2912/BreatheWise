"""
Deterministic Activity-Context Continuity & Environmental Eligibility (Phase 2B).

Pure backend helpers:
- Never trust model-generated confidence or eligibility flags.
- Never fetch environmental data or mutate activities.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from app.ai.models import AssistantWorkflowState
from app.ai.schemas import ActivityContext, ActivitySettingEnum


class EnvironmentalEligibilityResult(BaseModel):
    """Deterministic pre-application environmental eligibility decision."""

    model_config = ConfigDict(extra="forbid")
    eligible: bool
    reason: str
    setting: ActivitySettingEnum = ActivitySettingEnum.UNKNOWN


def resolve_effective_activity_context(
    *,
    current_context: ActivityContext | None,
    prior_context: ActivityContext | None,
    is_same_draft: bool,
    activity_replaced: bool = False,
) -> ActivityContext:
    """
    Conservatively resolve effective ActivityContext for the current draft/proposal.

    - Unrelated requests or replaced activities never inherit prior context.
    - Explicit setting changes ('outdoor' or 'indoor') replace prior context.
    - Schedule-only revisions/clarifications on the same draft preserve prior
      context when current_context.setting is 'unknown'.
    """
    if not is_same_draft or activity_replaced:
        return current_context or ActivityContext()

    if current_context is None:
        return prior_context or ActivityContext()

    if current_context.setting != ActivitySettingEnum.UNKNOWN:
        return current_context

    if prior_context is not None:
        return prior_context

    return current_context


def evaluate_environmental_eligibility(
    *,
    operation: str | None,
    is_ready_for_proposal: bool,
    workflow_state: str | None,
    activity_context: ActivityContext | None,
) -> EnvironmentalEligibilityResult:
    """
    Deterministically decide whether a validated request is eligible for
    future environmental evaluation (Phase 3 / 6C hook).
    """
    ctx = activity_context or ActivityContext()

    if not is_ready_for_proposal:
        return EnvironmentalEligibilityResult(
            eligible=False,
            reason="Draft is incomplete or awaiting clarification.",
            setting=ctx.setting,
        )

    if workflow_state in (
        AssistantWorkflowState.REJECTED.value,
        AssistantWorkflowState.EXPIRED.value,
        AssistantWorkflowState.SUPERSEDED.value,
        AssistantWorkflowState.APPLIED.value,
    ):
        return EnvironmentalEligibilityResult(
            eligible=False,
            reason=f"Workflow state '{workflow_state}' is not eligible for evaluation.",
            setting=ctx.setting,
        )

    if operation != "create_activity":
        return EnvironmentalEligibilityResult(
            eligible=False,
            reason=f"Operation '{operation or 'none'}' is not eligible; only outdoor create_activity is supported.",
            setting=ctx.setting,
        )

    if ctx.setting != ActivitySettingEnum.OUTDOOR:
        return EnvironmentalEligibilityResult(
            eligible=False,
            reason=f"Activity setting '{ctx.setting.value}' does not require outdoor evaluation.",
            setting=ctx.setting,
        )

    return EnvironmentalEligibilityResult(
        eligible=True,
        reason="Validated outdoor create_activity is eligible for environmental evaluation.",
        setting=ctx.setting,
    )
