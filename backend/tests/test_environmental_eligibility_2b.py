import pytest

from app.ai.environmental_eligibility import (
    evaluate_environmental_eligibility,
    resolve_effective_activity_context,
)
from app.ai.models import AssistantWorkflowState
from app.ai.schemas import ActivityCategoryEnum, ActivityContext, ActivitySettingEnum


def test_continuity_scheduling_clarification_preserves_outdoor():
    prior = ActivityContext(
        setting=ActivitySettingEnum.OUTDOOR,
        category=ActivityCategoryEnum.WALK,
        evidence=["in the park"],
    )
    # Schedule-only follow-up ("At 8 a.m.") has unknown setting
    current = ActivityContext(setting=ActivitySettingEnum.UNKNOWN)
    effective = resolve_effective_activity_context(
        current_context=current,
        prior_context=prior,
        is_same_draft=True,
    )
    assert effective.setting == ActivitySettingEnum.OUTDOOR
    assert effective.category == ActivityCategoryEnum.WALK


def test_continuity_explicit_indoor_replaces_outdoor():
    prior = ActivityContext(
        setting=ActivitySettingEnum.OUTDOOR,
        category=ActivityCategoryEnum.WALK,
        evidence=["in the park"],
    )
    current = ActivityContext(
        setting=ActivitySettingEnum.INDOOR,
        category=ActivityCategoryEnum.WALK,
        evidence=["Make it indoors"],
    )
    effective = resolve_effective_activity_context(
        current_context=current,
        prior_context=prior,
        is_same_draft=True,
    )
    assert effective.setting == ActivitySettingEnum.INDOOR


def test_continuity_unrelated_or_replaced_does_not_inherit():
    prior = ActivityContext(
        setting=ActivitySettingEnum.OUTDOOR,
        category=ActivityCategoryEnum.RUN,
        evidence=["outdoor run"],
    )
    current = ActivityContext(setting=ActivitySettingEnum.UNKNOWN)
    assert (
        resolve_effective_activity_context(
            current_context=current, prior_context=prior, is_same_draft=False
        ).setting
        == ActivitySettingEnum.UNKNOWN
    )
    assert (
        resolve_effective_activity_context(
            current_context=current,
            prior_context=prior,
            is_same_draft=True,
            activity_replaced=True,
        ).setting
        == ActivitySettingEnum.UNKNOWN
    )


@pytest.mark.parametrize(
    ("operation", "ready", "wf_state", "setting", "expected_eligible"),
    [
        ("create_activity", True, AssistantWorkflowState.PENDING_PROPOSAL.value, ActivitySettingEnum.OUTDOOR, True),
        ("create_activity", False, AssistantWorkflowState.PENDING_CLARIFICATION.value, ActivitySettingEnum.OUTDOOR, False),
        ("create_activity", True, AssistantWorkflowState.PENDING_PROPOSAL.value, ActivitySettingEnum.INDOOR, False),
        ("create_activity", True, AssistantWorkflowState.PENDING_PROPOSAL.value, ActivitySettingEnum.UNKNOWN, False),
        ("update_activity", True, AssistantWorkflowState.PENDING_PROPOSAL.value, ActivitySettingEnum.OUTDOOR, False),
        ("cancel_activity", True, AssistantWorkflowState.PENDING_PROPOSAL.value, ActivitySettingEnum.OUTDOOR, False),
        ("query_activities", True, None, ActivitySettingEnum.OUTDOOR, False),
        ("create_activity", True, AssistantWorkflowState.REJECTED.value, ActivitySettingEnum.OUTDOOR, False),
        ("create_activity", True, AssistantWorkflowState.EXPIRED.value, ActivitySettingEnum.OUTDOOR, False),
        ("create_activity", True, AssistantWorkflowState.SUPERSEDED.value, ActivitySettingEnum.OUTDOOR, False),
    ],
)
def test_eligibility_matrix(operation, ready, wf_state, setting, expected_eligible):
    res = evaluate_environmental_eligibility(
        operation=operation,
        is_ready_for_proposal=ready,
        workflow_state=wf_state,
        activity_context=ActivityContext(setting=setting),
    )
    assert res.eligible is expected_eligible
