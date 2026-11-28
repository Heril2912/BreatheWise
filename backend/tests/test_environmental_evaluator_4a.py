from datetime import UTC, datetime, timedelta
import pytest

from app.ai.environmental_eligibility import EnvironmentalEligibilityResult
from app.ai.environmental_evaluator import (
    AdviceSeverity,
    EvaluationStatus,
    UsAqiCategory,
    classify_us_aqi,
    evaluate_environmental_advice,
)
from app.ai.environmental_resolver import ForecastFact, GeoPoint, ResolvedTimeWindow, TimeResolutionStatus
from app.ai.forecast_adapter import ForecastCoverageStatus
from app.ai.schemas import ActivitySettingEnum


def _eligible() -> EnvironmentalEligibilityResult:
    return EnvironmentalEligibilityResult(
        eligible=True, reason="ok", setting=ActivitySettingEnum.OUTDOOR
    )


def _window() -> ResolvedTimeWindow:
    return ResolvedTimeWindow(
        status=TimeResolutionStatus.EXACT_START_UNKNOWN_DURATION,
        timezone="Asia/Kolkata",
        window_start_utc=datetime(2026, 12, 1, 2, 30, tzinfo=UTC),
        duration_known=False,
    )


def _fact(aqi: float | None, *, convention: str = "US_EPA", expired: bool = False) -> ForecastFact:
    now = datetime(2026, 11, 28, 17, 0, tzinfo=UTC)
    return ForecastFact(
        provider_id="open-meteo-air-quality",
        requested_location=GeoPoint(latitude=12.9716, longitude=77.5946),
        data_kind="forecast",
        aqi_convention=convention,
        variables={"us_aqi": aqi},
        units={"us_aqi": "USAQI"},
        coverage_start=now,
        coverage_end=now + timedelta(days=5),
        retrieved_at=now,
        expires_at=now - timedelta(minutes=1) if expired else now + timedelta(hours=1),
        attribution="Open-Meteo / CAMS (CC BY 4.0)",
    )


@pytest.mark.parametrize(
    ("aqi", "expected_cat", "expected_sev", "expected_review"),
    [
        (25.0, UsAqiCategory.GOOD, AdviceSeverity.NONE, False),
        (50.4, UsAqiCategory.GOOD, AdviceSeverity.NONE, False),
        (50.5, UsAqiCategory.MODERATE, AdviceSeverity.LOW, False),
        (120.0, UsAqiCategory.UNHEALTHY_FOR_SENSITIVE_GROUPS, AdviceSeverity.MODERATE, True),
        (175.0, UsAqiCategory.UNHEALTHY, AdviceSeverity.HIGH, True),
        (250.0, UsAqiCategory.VERY_UNHEALTHY, AdviceSeverity.VERY_HIGH, True),
        (350.0, UsAqiCategory.HAZARDOUS, AdviceSeverity.VERY_HIGH, True),
    ],
)
def test_us_aqi_boundaries_and_review_mapping(aqi, expected_cat, expected_sev, expected_review):
    cat, sev, review = classify_us_aqi(aqi)
    assert cat == expected_cat
    assert sev == expected_sev
    assert review is expected_review


def test_evaluator_handles_stale_unsupported_invalid_partial_and_ineligible():
    now = datetime(2026, 11, 28, 17, 0, tzinfo=UTC)

    # Ineligible
    r_inel = evaluate_environmental_advice(
        eligibility=EnvironmentalEligibilityResult(eligible=False, reason="indoor"),
        time_window=_window(),
        fact=_fact(180.0),
        coverage=ForecastCoverageStatus.COMPLETE,
        evaluated_at=now,
    )
    assert r_inel.status == EvaluationStatus.NOT_NEEDED

    # Stale
    r_stale = evaluate_environmental_advice(
        eligibility=_eligible(),
        time_window=_window(),
        fact=_fact(180.0, expired=True),
        coverage=ForecastCoverageStatus.COMPLETE,
        evaluated_at=now,
    )
    assert r_stale.status == EvaluationStatus.STALE

    # Unsupported convention
    r_conv = evaluate_environmental_advice(
        eligibility=_eligible(),
        time_window=_window(),
        fact=_fact(180.0, convention="EUROPEAN_AQI"),
        coverage=ForecastCoverageStatus.COMPLETE,
        evaluated_at=now,
    )
    assert r_conv.status == EvaluationStatus.UNSUPPORTED_CONVENTION

    # Negative / missing AQI
    r_neg = evaluate_environmental_advice(
        eligibility=_eligible(),
        time_window=_window(),
        fact=_fact(-5.0),
        coverage=ForecastCoverageStatus.COMPLETE,
        evaluated_at=now,
    )
    assert r_neg.status == EvaluationStatus.INVALID_OR_MISSING_DATA

    # Partial coverage
    r_part = evaluate_environmental_advice(
        eligibility=_eligible(),
        time_window=_window(),
        fact=_fact(160.0),
        coverage=ForecastCoverageStatus.PARTIAL,
        evaluated_at=now,
    )
    assert r_part.status == EvaluationStatus.PARTIAL
    assert r_part.requires_explicit_review is True
