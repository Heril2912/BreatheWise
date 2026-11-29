"""
Pre-Application Environmental Evaluation Pipeline (Phase 4B).

Connects:
  validated outdoor-create proposal
  → Phase 2B eligibility
  → Phase 3A place/time resolution
  → Phase 3C ForecastCacheService
  → Phase 4A deterministic evaluator

Never mutates activities or proposals. Provider I/O stays outside
activity mutation transactions.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.ai.environmental_eligibility import evaluate_environmental_eligibility
from app.ai.environmental_evaluator import (
    EnvironmentalEvaluationResult,
    EvaluationStatus,
    evaluate_environmental_advice,
)
from app.ai.environmental_resolver import (
    GeoPoint,
    PlaceResolutionStatus,
    PlaceSource,
    TimeResolutionStatus,
    resolve_place,
    resolve_time_window,
)
from app.ai.forecast_adapter import ForecastCoverageStatus, OpenMeteoAirQualityAdapter
from app.ai.forecast_cache import ForecastCacheService

logger = logging.getLogger(__name__)
from app.ai.schemas import (
    ActivityContext,
    ActivitySettingEnum,
    AssistantEnvironmentalReadResponse,
    AssistantProposeResponse,
    EnvironmentalQuestionKind,
    UpdateActivityPreview,
)


async def evaluate_proposal_environment(
    db: Session,
    *,
    outcome: AssistantProposeResponse,
    activity_context: ActivityContext | None,
    household_timezone: str,
    user_device_coordinates: GeoPoint | None = None,
    user_device_label: str | None = None,
    household_coordinates: GeoPoint | None = None,
    household_label: str | None = None,
    household_id: str | None = None,
    cache_service: ForecastCacheService | None = None,
    adapter: OpenMeteoAirQualityAdapter | None = None,
    evaluated_at: datetime | None = None,
) -> EnvironmentalEvaluationResult:
    """Run pre-application environmental evaluation for a validated proposal."""
    now = evaluated_at or datetime.now(UTC)
    op = outcome.operation
    op_name = getattr(op, "operation", None)

    eligibility = evaluate_environmental_eligibility(
        operation=op_name,
        is_ready_for_proposal=True,
        workflow_state="pending_proposal",
        activity_context=activity_context,
    )
    logger.info(
        "env_pipeline_eligibility operation=%s setting=%s eligible=%s reason=%s",
        op_name,
        activity_context.setting.value if activity_context else "unknown",
        eligibility.eligible,
        eligibility.reason,
    )

    if not eligibility.eligible:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.NOT_NEEDED,
            recommendation=eligibility.reason,
            evaluated_at=now,
        )

    place = resolve_place(
        timezone=household_timezone,
        explicit_location_text=getattr(op, "location", None),
        user_device_coordinates=user_device_coordinates,
        user_device_label=user_device_label,
        household_coordinates=household_coordinates,
        household_label=household_label,
        household_id=household_id,
    )
    time_window = resolve_time_window(
        timezone=household_timezone,
        scheduled_start=getattr(op, "scheduled_start", None),
        scheduled_end=getattr(op, "scheduled_end", None),
        scheduled_date=getattr(op, "scheduled_date", None),
    )

    logger.info(
        "env_pipeline_place_time place_status=%s place_source=%s time_status=%s",
        place.status.value,
        place.source.value,
        time_window.status.value,
    )

    cid = uuid.uuid4().hex[:8]
    interval_desc = (
        f"{time_window.window_start_utc.isoformat()}..{time_window.window_end_utc.isoformat()}"
        if time_window.window_start_utc and time_window.window_end_utc
        else str(time_window.local_date or "unresolved")
    )
    logger.info(
        "AQI_EVAL_START correlation_id=%s purpose=create_proposal provider=open-meteo-air-quality interval=%s timezone=%s convention=US_EPA cache=disabled place_status=%s place_source=%s",
        cid,
        interval_desc,
        household_timezone,
        place.status.value,
        place.source.value,
    )

    if (
        place.status != PlaceResolutionStatus.RESOLVED
        or time_window.status == TimeResolutionStatus.UNRESOLVED_SCHEDULE
    ):
        reason = place.reason if place.status != PlaceResolutionStatus.RESOLVED else time_window.reason
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.INSUFFICIENT_CONTEXT,
            time_precision=time_window.status,
            recommendation=reason or "Insufficient location or schedule context for environmental evaluation.",
            evaluated_at=now,
            request_id=cid,
        )

    cache = cache_service or ForecastCacheService()
    try:
        cache_res = await cache.get_or_fetch_forecast(
            db,
            place=place,
            time_window=time_window,
            adapter=adapter,
            correlation_id=cid,
        )
    except TypeError:
        cache_res = await cache.get_or_fetch_forecast(
            db,
            place=place,
            time_window=time_window,
            adapter=adapter,
        )

    eval_res = evaluate_environmental_advice(
        eligibility=eligibility,
        time_window=time_window,
        fact=cache_res.fact,
        coverage=cache_res.coverage if cache_res.fact is not None else ForecastCoverageStatus.UNAVAILABLE,
        evaluated_at=now,
    )
    eval_res.request_id = cid
    if place.coordinates is not None:
        eval_res.requested_lat = round(place.coordinates.latitude, 4)
        eval_res.requested_lon = round(place.coordinates.longitude, 4)
    eval_res.location_label = place.label
    if place.source == PlaceSource.EXPLICIT_ACTIVITY:
        eval_res.location_source = "activity location"
    elif place.source == PlaceSource.HOUSEHOLD_AREA:
        eval_res.location_source = "household location"
    elif place.source == PlaceSource.USER_DEVICE:
        eval_res.location_source = "device location"

    if cache_res.fact is not None:
        eval_res.provider_name = "Open-Meteo Air Quality (CAMS)"
        eval_res.data_kind = cache_res.fact.data_kind
        sample_ts = cache_res.fact.sample_valid_times[0] if cache_res.fact.sample_valid_times else None
        eval_res.sample_valid_time = sample_ts
        if sample_ts is not None and time_window.window_start_utc is not None:
            eval_res.sample_offset_minutes = round(
                (sample_ts - time_window.window_start_utc).total_seconds() / 60.0
            )
        if cache_res.fact.returned_grid_location is not None:
            eval_res.grid_lat = round(cache_res.fact.returned_grid_location.latitude, 4)
            eval_res.grid_lon = round(cache_res.fact.returned_grid_location.longitude, 4)
    logger.info(
        "AQI_EVAL_DONE correlation_id=%s status=%s severity=%s requires_review=%s",
        cid,
        eval_res.status.value,
        eval_res.advice_severity.value,
        eval_res.requires_explicit_review,
    )
    return eval_res


class AcceptanceDecision(str, Enum):
    PROCEED_WITH_APPLY = "proceed_with_apply"
    REQUIRE_RE_REVIEW = "require_re_review"


class AcceptanceCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: AcceptanceDecision
    evaluation: EnvironmentalEvaluationResult
    material_change_reason: str | None = None


def has_material_environmental_change(
    prior: EnvironmentalEvaluationResult,
    refreshed: EnvironmentalEvaluationResult,
) -> tuple[bool, str | None]:
    """
    Compare semantic environmental basis between prior and refreshed evaluations.
    Ignores timestamps and harmless wording differences.
    """
    if prior.policy_version != refreshed.policy_version:
        return True, "Environmental policy version changed."
    if prior.aqi_convention != refreshed.aqi_convention:
        return True, "AQI convention changed."
    if prior.requires_explicit_review != refreshed.requires_explicit_review:
        return True, "Explicit review requirement changed."
    if prior.advice_severity != refreshed.advice_severity:
        return True, f"Advice severity changed from {prior.advice_severity.value} to {refreshed.advice_severity.value}."
    if prior.status != refreshed.status:
        return True, f"Evaluation status changed from {prior.status.value} to {refreshed.status.value}."
    return False, None


async def revalidate_environmental_basis_for_acceptance(
    db: Session,
    *,
    prior_evaluation: EnvironmentalEvaluationResult | None,
    outcome: AssistantProposeResponse,
    activity_context: ActivityContext | None,
    household_timezone: str,
    user_device_coordinates: GeoPoint | None = None,
    user_device_label: str | None = None,
    household_coordinates: GeoPoint | None = None,
    household_label: str | None = None,
    household_id: str | None = None,
    cache_service: ForecastCacheService | None = None,
    adapter: OpenMeteoAirQualityAdapter | None = None,
    accepted_at: datetime | None = None,
) -> AcceptanceCheckResult | None:
    """
    Validate environmental basis at proposal acceptance time.
    Reuses valid unexpired evaluations without a provider call; refreshes only
    when expired, and requires re-review if the basis materially changed.
    """
    if prior_evaluation is None or prior_evaluation.status == EvaluationStatus.NOT_NEEDED:
        return None

    now = accepted_at or datetime.now(UTC)
    if prior_evaluation.valid_until is not None and prior_evaluation.valid_until > now:
        return AcceptanceCheckResult(
            decision=AcceptanceDecision.PROCEED_WITH_APPLY,
            evaluation=prior_evaluation,
        )

    refreshed = await evaluate_proposal_environment(
        db,
        outcome=outcome,
        activity_context=activity_context,
        household_timezone=household_timezone,
        household_coordinates=household_coordinates,
        household_id=household_id,
        cache_service=cache_service,
        adapter=adapter,
        evaluated_at=now,
    )
    changed, reason = has_material_environmental_change(prior_evaluation, refreshed)
    if changed:
        return AcceptanceCheckResult(
            decision=AcceptanceDecision.REQUIRE_RE_REVIEW,
            evaluation=refreshed,
            material_change_reason=reason,
        )
    return AcceptanceCheckResult(
        decision=AcceptanceDecision.PROCEED_WITH_APPLY,
        evaluation=refreshed,
    )


# ---------------------------------------------------------------------------
# Phase 5B: Update-Proposal Reassessment, Bounded Upcoming Batch & Lifecycle
# ---------------------------------------------------------------------------

RELEVANT_UPDATE_FIELDS = frozenset({"scheduled_date", "scheduled_start", "scheduled_end", "location"})
UPCOMING_HORIZON_DAYS = 5
UPCOMING_MAX_ACTIVITIES = 10
UPCOMING_MAX_PROVIDER_REQUESTS = 4


def is_relevant_environmental_update(
    op: UpdateActivityPreview,
    activity_context: ActivityContext | None = None,
) -> bool:
    """Return True only when an update changes schedule, location, or setting."""
    changed_keys = set((op.proposed_changes or {}).keys()) | set(op.clear_fields or [])
    if changed_keys & RELEVANT_UPDATE_FIELDS:
        return True
    return bool(
        activity_context is not None
        and activity_context.setting
        in (ActivitySettingEnum.OUTDOOR, ActivitySettingEnum.INDOOR)
    )


def build_effective_update_candidate(
    op: UpdateActivityPreview,
) -> tuple[str | None, date | None, datetime | None, datetime | None]:
    """Merge before_state + proposed_changes + clear_fields into effective schedule/location."""
    before = op.before_state or {}
    changes = op.proposed_changes or {}
    clears = set(op.clear_fields or [])

    def _pick(field: str) -> object | None:
        if field in clears:
            return None
        if field in changes:
            return changes[field]
        return before.get(field)

    loc = _pick("location")
    raw_date = _pick("scheduled_date")
    raw_start = _pick("scheduled_start")
    raw_end = _pick("scheduled_end")

    eff_date = date.fromisoformat(raw_date) if isinstance(raw_date, str) else raw_date
    eff_start = datetime.fromisoformat(raw_start) if isinstance(raw_start, str) else raw_start
    eff_end = datetime.fromisoformat(raw_end) if isinstance(raw_end, str) else raw_end
    return (str(loc) if loc else None, eff_date, eff_start, eff_end)


async def evaluate_update_proposal_environment(
    db: Session,
    *,
    op: UpdateActivityPreview,
    activity_context: ActivityContext | None,
    household_timezone: str,
    user_device_coordinates: GeoPoint | None = None,
    user_device_label: str | None = None,
    household_coordinates: GeoPoint | None = None,
    household_label: str | None = None,
    household_id: str | None = None,
    cache_service: ForecastCacheService | None = None,
    adapter: OpenMeteoAirQualityAdapter | None = None,
    evaluated_at: datetime | None = None,
) -> EnvironmentalEvaluationResult:
    """Evaluate environmental impact for a relevant update_activity proposal."""
    now = evaluated_at or datetime.now(UTC)
    if not is_relevant_environmental_update(op, activity_context):
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.NOT_NEEDED,
            recommendation="Update does not affect schedule, location, or setting.",
            evaluated_at=now,
        )

    if activity_context is not None and activity_context.setting == ActivitySettingEnum.INDOOR:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.NOT_NEEDED,
            recommendation="Updated to indoor setting; outdoor air quality review is not needed.",
            evaluated_at=now,
        )

    location, eff_date, eff_start, eff_end = build_effective_update_candidate(op)
    place = resolve_place(
        timezone=household_timezone,
        explicit_location_text=location,
        household_coordinates=household_coordinates,
        household_id=household_id,
    )
    time_window = resolve_time_window(
        timezone=household_timezone,
        scheduled_start=eff_start,
        scheduled_end=eff_end,
        scheduled_date=eff_date,
    )

    logger.info(
        "env_pipeline_place_time place_status=%s place_source=%s time_status=%s",
        place.status.value,
        place.source.value,
        time_window.status.value,
    )

    if (
        place.status != PlaceResolutionStatus.RESOLVED
        or time_window.status == TimeResolutionStatus.UNRESOLVED_SCHEDULE
    ):
        reason = place.reason if place.status != PlaceResolutionStatus.RESOLVED else time_window.reason
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.INSUFFICIENT_CONTEXT,
            time_precision=time_window.status,
            recommendation=reason or "Insufficient location or schedule context for environmental evaluation.",
            evaluated_at=now,
        )

    cache = cache_service or ForecastCacheService()
    cache_res = await cache.get_or_fetch_forecast(
        db,
        place=place,
        time_window=time_window,
        adapter=adapter,
        now=now,
    )
    if not cache_res.forecast or not cache_res.forecast.facts:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.INVALID_OR_MISSING_DATA,
            time_precision=time_window.status,
            coverage=ForecastCoverageStatus.MISSING,
            recommendation=cache_res.error_message or "Air quality forecast data is unavailable.",
            evaluated_at=now,
        )

    return evaluate_environmental_advice(
        eligibility=evaluate_environmental_eligibility(
            operation="create_activity",
            is_ready_for_proposal=True,
            workflow_state="pending_proposal",
            activity_context=activity_context,
        ),
        time_window=time_window,
        facts=cache_res.forecast.facts,
        coverage=cache_res.forecast.coverage,
        evaluated_at=now,
        valid_until=cache_res.expires_at,
    )


class UpcomingActivityAdviceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activity_id: str
    title: str
    evaluation: EnvironmentalEvaluationResult


class UpcomingReassessmentResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    processed_count: int = 0
    skipped_count: int = 0
    limited_count: int = 0
    provider_requests: int = 0
    items: list[UpcomingActivityAdviceItem] = Field(default_factory=list)


async def reassess_upcoming_activities(
    db: Session,
    *,
    household_id: str,
    activities: list[object],
    household_timezone: str,
    household_coordinates: GeoPoint | None = None,
    cache_service: ForecastCacheService | None = None,
    adapter: OpenMeteoAirQualityAdapter | None = None,
    evaluated_at: datetime | None = None,
) -> UpcomingReassessmentResult:
    """Bounded read-only environmental reassessment for upcoming planned activities."""
    now = evaluated_at or datetime.now(UTC)
    horizon_end = now.date() + timedelta(days=UPCOMING_HORIZON_DAYS)
    cache = cache_service or ForecastCacheService()
    result = UpcomingReassessmentResult()
    seen_place_keys: set[str] = set()

    eligible: list[object] = []
    for act in activities:
        status_val = getattr(act, "status", None)
        if status_val in ("cancelled", "completed"):
            result.skipped_count += 1
            continue
        act_date = getattr(act, "scheduled_date", None)
        act_start = getattr(act, "scheduled_start", None)
        eff_date = act_start.date() if act_start is not None else act_date
        if eff_date is None or eff_date < now.date() or eff_date > horizon_end:
            result.skipped_count += 1
            continue
        eligible.append(act)

    if len(eligible) > UPCOMING_MAX_ACTIVITIES:
        result.limited_count += len(eligible) - UPCOMING_MAX_ACTIVITIES
        eligible = eligible[:UPCOMING_MAX_ACTIVITIES]

    for act in eligible:
        place = resolve_place(
            timezone=household_timezone,
            explicit_location_text=getattr(act, "location", None),
            household_coordinates=household_coordinates,
            household_id=household_id,
        )
        time_window = resolve_time_window(
            timezone=household_timezone,
            scheduled_start=getattr(act, "scheduled_start", None),
            scheduled_end=getattr(act, "scheduled_end", None),
            scheduled_date=getattr(act, "scheduled_date", None),
        )
        if (
            place.status != PlaceResolutionStatus.RESOLVED
            or time_window.status == TimeResolutionStatus.UNRESOLVED_SCHEDULE
        ):
            result.skipped_count += 1
            continue

        place_key = f"{place.latitude:.3f},{place.longitude:.3f}" if place.latitude and place.longitude else (place.resolved_name or "default")
        if place_key not in seen_place_keys:
            if result.provider_requests >= UPCOMING_MAX_PROVIDER_REQUESTS:
                result.limited_count += 1
                continue
            seen_place_keys.add(place_key)
            result.provider_requests += 1

        cache_res = await cache.get_or_fetch_forecast(
            db,
            place=place,
            time_window=time_window,
            adapter=adapter,
            now=now,
        )
        if not cache_res.forecast or not cache_res.forecast.facts:
            eval_res = EnvironmentalEvaluationResult(
                status=EvaluationStatus.INVALID_OR_MISSING_DATA,
                time_precision=time_window.status,
                coverage=ForecastCoverageStatus.MISSING,
                recommendation=cache_res.error_message or "Air quality forecast data is unavailable.",
                evaluated_at=now,
            )
        else:
            eval_res = evaluate_environmental_advice(
                eligibility=evaluate_environmental_eligibility(
                    operation="create_activity",
                    is_ready_for_proposal=True,
                    workflow_state="pending_proposal",
                    activity_context=None,
                ),
                time_window=time_window,
                facts=cache_res.forecast.facts,
                coverage=cache_res.forecast.coverage,
                evaluated_at=now,
                valid_until=cache_res.expires_at,
            )
        result.processed_count += 1
        result.items.append(
            UpcomingActivityAdviceItem(
                activity_id=str(getattr(act, "id", "")),
                title=str(getattr(act, "title", "")),
                evaluation=eval_res,
            )
        )

    return result


def compute_advice_basis_key(
    *,
    household_id: str,
    target_id: str,
    evaluation: EnvironmentalEvaluationResult,
) -> str:
    """Deterministic semantic key for advice deduplication and dismissal tracking."""
    raw = "|".join(
        [
            household_id,
            target_id,
            evaluation.policy_version,
            evaluation.aqi_convention,
            evaluation.official_category.value if evaluation.official_category else "none",
            evaluation.advice_severity.value,
            str(evaluation.requires_explicit_review),
            evaluation.status.value,
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def should_resurface_dismissed_advice(
    dismissed_basis: EnvironmentalEvaluationResult,
    refreshed: EnvironmentalEvaluationResult,
) -> tuple[bool, str | None]:
    """Return True only when a material environmental change warrants resurfacing."""
    return has_material_environmental_change(dismissed_basis, refreshed)


# ---------------------------------------------------------------------------
# Phase 5C: Read-Only Environmental Questions & Conditional Home Guidance
# ---------------------------------------------------------------------------


def build_conditional_home_guidance(
    *,
    purifier_ownership: str = "unknown",
    ventilation_constraint: str | None = None,
    indoor_source_reported: str | None = None,
) -> list[str]:
    """Return concise, evidence-backed conditional home guidance."""
    guidance: list[str] = []
    if indoor_source_reported:
        guidance.append(
            f"Reduce indoor pollution sources first (for example, limit or ventilate {indoor_source_reported})."
        )
    else:
        guidance.append(
            "Reduce indoor pollution sources first (avoid indoor smoking, candles, or unvented combustion)."
        )

    if ventilation_constraint:
        guidance.append(
            f"Keep necessary ventilation/cooling in mind ({ventilation_constraint}); open windows only when outdoor air quality is cleaner and temperatures allow."
        )
    else:
        guidance.append(
            "Ventilate with outdoor air when outdoor air quality is cleaner and indoor temperatures allow, rather than sealing every window."
        )

    if purifier_ownership == "yes":
        guidance.append(
            "Run your portable HEPA air cleaner (or MERV-13+ HVAC filtration) sized for the room; note that particle filtration does not remove all gases."
        )
    elif purifier_ownership == "no":
        guidance.append(
            "Without a portable air cleaner, prioritize source control and timing ventilation for cleaner outdoor periods."
        )
    else:
        guidance.append(
            "If you have an appropriate portable air cleaner (HEPA) or upgraded HVAC filter, running it can help reduce indoor particles, though it does not remove all gases."
        )
    return guidance


def classify_environmental_question(text: str) -> EnvironmentalQuestionKind | None:
    """Deterministically classify read-only environmental/home-guidance questions."""
    import re

    low = text.strip().lower()
    if not low:
        return None
    # Do not intercept explicit scheduling/mutation commands
    if re.search(
        r"\b(?:schedule|scheduled|add|create|book|move|reschedule|update|cancel|delete)\b",
        low,
    ):
        return None

    is_question_or_info = low.endswith("?") or any(
        low.startswith(p) or f" {p}" in low
        for p in ("what ", "how ", "is ", "are ", "should ", "can ", "could ", "tell me ", "check ")
    )
    if not is_question_or_info:
        return None

    has_weather = any(w in low for w in ("weather", "temperature", "rain", "forecast"))
    has_aqi = any(w in low for w in ("air quality", "aqi", "pollution", "smoke", "pm2.5"))
    has_suitability = any(w in low for w in ("suitable", "good time for", "safe to go", "walk outside", "outdoor walk"))
    has_home = any(
        w in low
        for w in (
            "open the window",
            "open windows",
            "at home",
            "indoors",
            "purifier",
            "air cleaner",
            "indoor air",
        )
    )

    if has_home and not has_weather:
        return EnvironmentalQuestionKind.HOME_GUIDANCE
    if has_suitability:
        return EnvironmentalQuestionKind.SUITABILITY
    if has_weather and has_aqi:
        return EnvironmentalQuestionKind.COMBINED
    if has_aqi or has_home:
        return EnvironmentalQuestionKind.AQI if has_aqi else EnvironmentalQuestionKind.HOME_GUIDANCE
    if has_weather:
        return EnvironmentalQuestionKind.WEATHER
    return None


async def answer_environmental_question(
    db: Session,
    *,
    text: str,
    question_kind: EnvironmentalQuestionKind,
    household_timezone: str,
    user_device_coordinates: GeoPoint | None = None,
    user_device_label: str | None = None,
    household_coordinates: GeoPoint | None = None,
    household_label: str | None = None,
    household_id: str | None = None,
    cache_service: ForecastCacheService | None = None,
    adapter: OpenMeteoAirQualityAdapter | None = None,
    evaluated_at: datetime | None = None,
) -> AssistantEnvironmentalReadResponse:
    """Answer a read-only environmental or home-guidance question without mutating activities."""
    now = evaluated_at or datetime.now(UTC)
    place = resolve_place(
        timezone=household_timezone,
        explicit_location_text=None,
        user_device_coordinates=user_device_coordinates,
        user_device_label=user_device_label,
        household_coordinates=household_coordinates,
        household_label=household_label,
        household_id=household_id,
    )
    time_window = resolve_time_window(
        timezone=household_timezone,
        scheduled_start=None,
        scheduled_end=None,
        scheduled_date=now.date(),
    )

    aqi_available = False
    aqi_summary: str | None = None
    aqi_convention: str | None = None
    official_category: str | None = None
    advice_severity: str | None = None
    limitations: list[str] = []
    evidence_ids: list[str] = []

    needs_aqi = question_kind in (
        EnvironmentalQuestionKind.AQI,
        EnvironmentalQuestionKind.SUITABILITY,
        EnvironmentalQuestionKind.COMBINED,
        EnvironmentalQuestionKind.HOME_GUIDANCE,
    )
    if needs_aqi and place.status == PlaceResolutionStatus.RESOLVED:
        cache = cache_service or ForecastCacheService()
        try:
            cache_res = await cache.get_or_fetch_forecast(
                db,
                place=place,
                time_window=time_window,
                adapter=adapter,
            )
            if cache_res.fact is not None:
                eval_res = evaluate_environmental_advice(
                    eligibility=evaluate_environmental_eligibility(
                        operation="create_activity",
                        is_ready_for_proposal=True,
                        workflow_state="pending_proposal",
                        activity_context=None,
                    ),
                    time_window=time_window,
                    fact=cache_res.fact,
                    coverage=cache_res.coverage,
                    evaluated_at=now,
                )
                aqi_available = eval_res.aqi_value is not None
                aqi_convention = eval_res.aqi_convention
                official_category = eval_res.official_category.value if eval_res.official_category else None
                advice_severity = eval_res.advice_severity.value
                aqi_summary = eval_res.recommendation
                evidence_ids.extend(eval_res.evidence_ids)
                if eval_res.coverage == ForecastCoverageStatus.PARTIAL:
                    limitations.append("Partial hourly forecast coverage; values represent model-averaged estimates.")
            else:
                limitations.append("Air quality forecast data is currently unavailable.")
        except Exception:
            limitations.append("Air quality forecast data is currently unavailable.")
    elif needs_aqi:
        limitations.append("Household location is not configured; outdoor AQI could not be resolved.")

    weather_available = False
    weather_summary: str | None = None
    if question_kind in (EnvironmentalQuestionKind.WEATHER, EnvironmentalQuestionKind.COMBINED):
        limitations.append("Normalized weather forecast provider is not configured in this environment.")

    home_guidance: list[str] = []
    if question_kind in (EnvironmentalQuestionKind.HOME_GUIDANCE, EnvironmentalQuestionKind.SUITABILITY):
        home_guidance = build_conditional_home_guidance(purifier_ownership="unknown")
        if "epa-air-cleaners-home-2024" not in evidence_ids:
            evidence_ids.append("epa-air-cleaners-home-2024")

    parts: list[str] = []
    if weather_summary:
        parts.append(weather_summary)
    if aqi_summary:
        parts.append(aqi_summary)
    if home_guidance:
        parts.append(home_guidance[0])
    if not parts:
        parts.append(
            "I couldn't retrieve live forecast data right now, so I cannot confirm outdoor conditions."
        )

    return AssistantEnvironmentalReadResponse(
        question_kind=question_kind,
        location_label=getattr(place, "location_label", None) if place.status == PlaceResolutionStatus.RESOLVED else None,
        period_label=now.date().isoformat(),
        weather_summary=weather_summary,
        weather_available=weather_available,
        aqi_summary=aqi_summary,
        aqi_available=aqi_available,
        aqi_convention=aqi_convention,
        official_category=official_category,
        advice_severity=advice_severity,
        home_guidance=home_guidance,
        evidence_ids=evidence_ids,
        limitations=limitations,
        assistant_message=" ".join(parts),
    )
