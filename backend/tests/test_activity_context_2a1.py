import pytest

from app.ai.schemas import (
    ActivityCategoryEnum,
    ActivitySettingEnum,
    RawProposeDecision,
    extract_activity_context,
)


@pytest.mark.parametrize(
    ("setting", "category", "evidence", "expected_setting", "expected_category"),
    [
        ("outdoor", "walk", "in the park", ActivitySettingEnum.OUTDOOR, ActivityCategoryEnum.WALK),
        ("indoor", "walk", "treadmill", ActivitySettingEnum.INDOOR, ActivityCategoryEnum.WALK),
        ("indoor", "cycling", "indoor cycling", ActivitySettingEnum.INDOOR, ActivityCategoryEnum.CYCLING),
        ("unknown", "walk", None, ActivitySettingEnum.UNKNOWN, ActivityCategoryEnum.WALK),
        ("indoor", "commute", "drive to work", ActivitySettingEnum.INDOOR, ActivityCategoryEnum.COMMUTE),
        (None, None, None, ActivitySettingEnum.UNKNOWN, ActivityCategoryEnum.UNKNOWN),
        (None, "invalid_sport", None, ActivitySettingEnum.UNKNOWN, ActivityCategoryEnum.UNKNOWN),
    ],
)
def test_extract_activity_context_mapping(
    setting, category, evidence, expected_setting, expected_category
):
    raw = RawProposeDecision(
        decision="propose",
        operations=[
            {
                "operation": "create_activity",
                "title": "Test activity",
                "scheduled_date": "2026-12-01",
            }
        ],
        activity_setting=setting,
        activity_category=category,
        activity_setting_evidence=evidence,
    )
    ctx = extract_activity_context(raw)
    assert ctx.setting == expected_setting
    assert ctx.category == expected_category
    if evidence:
        assert ctx.evidence == [evidence]
    else:
        assert ctx.evidence == []
