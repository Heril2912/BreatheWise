"""
Backend AQI Policy Foundation, Evidence Registry & Deterministic Evaluator (Phase 4A).

Pure deterministic evaluation:
- No HTTP requests, no database writes, no LLM calls.
- Separates official US EPA AQI category from BreatheWise advice severity
  and explicit-review recommendation.
"""

from __future__ import annotations

import math
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from app.ai.environmental_eligibility import EnvironmentalEligibilityResult
from app.ai.environmental_resolver import (
    ForecastFact,
    ResolvedTimeWindow,
    TimeResolutionStatus,
)
from app.ai.forecast_adapter import ForecastCoverageStatus

ENVIRONMENTAL_POLICY_VERSION = "2026-11-28.us-epa.v1"
SUPPORTED_AQI_CONVENTION = "US_EPA"


class EvidenceEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_id: str
    publisher: str
    source_url: str
    statement: str
    aqi_convention: str
    limitations: str
    review_date: str


EVIDENCE_REGISTRY: dict[str, EvidenceEntry] = {
    "epa-aqi-basics-2024": EvidenceEntry(
        evidence_id="epa-aqi-basics-2024",
        publisher="U.S. Environmental Protection Agency (AirNow)",
        source_url="https://www.airnow.gov/aqi/aqi-basics/",
        statement="Official US EPA AQI 0-500+ category bands (Good, Moderate, USG, Unhealthy, Very Unhealthy, Hazardous).",
        aqi_convention="US_EPA",
        limitations="General public guidance; does not account for individual medical conditions.",
        review_date="2026-11-28",
    ),
    "open-meteo-cams-2026": EvidenceEntry(
        evidence_id="open-meteo-cams-2026",
        publisher="Open-Meteo / CAMS",
        source_url="https://open-meteo.com/en/docs/air-quality-api",
        statement="Hourly model-averaged US AQI forecast values.",
        aqi_convention="US_EPA",
        limitations="Grid-averaged model output; missing values are null and not interpolated.",
        review_date="2026-11-28",
    ),
    "epa-air-cleaners-home-2024": EvidenceEntry(
        evidence_id="epa-air-cleaners-home-2024",
        publisher="U.S. Environmental Protection Agency (Indoor Air Quality)",
        source_url="https://www.epa.gov/indoor-air-quality-iaq/guide-air-cleaners-home",
        statement="Portable air cleaners and HVAC filters can help reduce indoor particulate matter when paired with source control and appropriate ventilation.",
        aqi_convention="US_EPA",
        limitations="Particle filtration does not remove all gases; effectiveness depends on room size, CADR, and outdoor air exchange.",
        review_date="2026-11-28",
    ),
}


class UsAqiCategory(str, Enum):
    GOOD = "good"
    MODERATE = "moderate"
    UNHEALTHY_FOR_SENSITIVE_GROUPS = "unhealthy_for_sensitive_groups"
    UNHEALTHY = "unhealthy"
    VERY_UNHEALTHY = "very_unhealthy"
    HAZARDOUS = "hazardous"


class AdviceSeverity(str, Enum):
    NONE = "none"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    VERY_HIGH = "very_high"


class EvaluationStatus(str, Enum):
    EVALUATED = "evaluated"
    PARTIAL = "partial"
    NOT_NEEDED = "not_needed"
    STALE = "stale"
    UNSUPPORTED_CONVENTION = "unsupported_convention"
    INVALID_OR_MISSING_DATA = "invalid_or_missing_data"
    INSUFFICIENT_CONTEXT = "insufficient_context"


class EnvironmentalEvaluationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: EvaluationStatus
    policy_version: str = ENVIRONMENTAL_POLICY_VERSION
    aqi_convention: str = SUPPORTED_AQI_CONVENTION
    official_category: UsAqiCategory | None = None
    advice_severity: AdviceSeverity = AdviceSeverity.NONE
    requires_explicit_review: bool = False
    aqi_value: float | None = None
    time_precision: TimeResolutionStatus | None = None
    coverage: ForecastCoverageStatus | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    recommendation: str
    evaluated_at: datetime
    valid_until: datetime | None = None
    request_id: str | None = None
    provider_name: str | None = None
    data_kind: str | None = None
    sample_valid_time: datetime | None = None
    sample_offset_minutes: int | None = None
    location_label: str | None = None
    location_source: str | None = None
    requested_lat: float | None = None
    requested_lon: float | None = None
    grid_lat: float | None = None
    grid_lon: float | None = None


def classify_us_aqi(value: float) -> tuple[UsAqiCategory, AdviceSeverity, bool]:
    """
    Map a finite non-negative US AQI value to:
    (official_category, advice_severity, requires_explicit_review).
    Uses continuous half-open bands (e.g. <50.5, <100.5) so fractional values have no gaps.
    """
    if value < 50.5:
        return UsAqiCategory.GOOD, AdviceSeverity.NONE, False
    if value < 100.5:
        return UsAqiCategory.MODERATE, AdviceSeverity.LOW, False
    if value < 150.5:
        return UsAqiCategory.UNHEALTHY_FOR_SENSITIVE_GROUPS, AdviceSeverity.MODERATE, True
    if value < 200.5:
        return UsAqiCategory.UNHEALTHY, AdviceSeverity.HIGH, True
    if value < 300.5:
        return UsAqiCategory.VERY_UNHEALTHY, AdviceSeverity.VERY_HIGH, True
    return UsAqiCategory.HAZARDOUS, AdviceSeverity.VERY_HIGH, True


def evaluate_environmental_advice(
    *,
    eligibility: EnvironmentalEligibilityResult,
    time_window: ResolvedTimeWindow,
    fact: ForecastFact | None,
    coverage: ForecastCoverageStatus,
    evaluated_at: datetime,
) -> EnvironmentalEvaluationResult:
    """Pure deterministic environmental advice evaluator."""
    if not eligibility.eligible:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.NOT_NEEDED,
            time_precision=time_window.status,
            coverage=coverage,
            recommendation=eligibility.reason,
            evaluated_at=evaluated_at,
        )

    if time_window.status == TimeResolutionStatus.UNRESOLVED_SCHEDULE:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.INSUFFICIENT_CONTEXT,
            time_precision=time_window.status,
            coverage=coverage,
            recommendation=time_window.reason or "Schedule is unresolved.",
            evaluated_at=evaluated_at,
        )

    if fact is None:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.INVALID_OR_MISSING_DATA,
            time_precision=time_window.status,
            coverage=coverage,
            recommendation="No forecast facts available for the requested period.",
            evaluated_at=evaluated_at,
        )

    if fact.expires_at <= evaluated_at:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.STALE,
            time_precision=time_window.status,
            coverage=coverage,
            recommendation="Forecast facts have expired and cannot be used as a current basis.",
            evaluated_at=evaluated_at,
            valid_until=fact.expires_at,
        )

    if fact.aqi_convention != SUPPORTED_AQI_CONVENTION:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.UNSUPPORTED_CONVENTION,
            aqi_convention=fact.aqi_convention,
            time_precision=time_window.status,
            coverage=coverage,
            recommendation=f"Unsupported AQI convention '{fact.aqi_convention}'; expected '{SUPPORTED_AQI_CONVENTION}'.",
            evaluated_at=evaluated_at,
        )

    raw_aqi = fact.variables.get("us_aqi")
    if raw_aqi is None or not math.isfinite(raw_aqi) or raw_aqi < 0:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.INVALID_OR_MISSING_DATA,
            time_precision=time_window.status,
            coverage=coverage,
            recommendation="US AQI value is missing or invalid.",
            evaluated_at=evaluated_at,
            valid_until=fact.expires_at,
        )

    category, severity, requires_review = classify_us_aqi(raw_aqi)
    status = (
        EvaluationStatus.PARTIAL
        if coverage == ForecastCoverageStatus.PARTIAL
        else EvaluationStatus.EVALUATED
    )
    precision_note = (
        " (start-time sample only; full duration not evaluated)"
        if time_window.status == TimeResolutionStatus.EXACT_START_UNKNOWN_DURATION
        else " (date-level summary)"
        if time_window.status == TimeResolutionStatus.DATE_ONLY_CALENDAR_DAY
        else ""
    )
    partial_note = " Partial coverage: uncovered hours were not evaluated." if status == EvaluationStatus.PARTIAL else ""

    if requires_review:
        rec = f"Forecast US AQI is {raw_aqi:.0f} ({category.value.replace('_', ' ')}). Consider reviewing or adjusting outdoor plans{precision_note}.{partial_note}"
    else:
        rec = f"Forecast US AQI is {raw_aqi:.0f} ({category.value.replace('_', ' ')}){precision_note}.{partial_note}"

    return EnvironmentalEvaluationResult(
        status=status,
        official_category=category,
        advice_severity=severity,
        requires_explicit_review=requires_review,
        aqi_value=raw_aqi,
        time_precision=time_window.status,
        coverage=coverage,
        evidence_ids=["epa-aqi-basics-2024", "open-meteo-cams-2026"],
        recommendation=rec,
        evaluated_at=evaluated_at,
        valid_until=fact.expires_at,
    )
