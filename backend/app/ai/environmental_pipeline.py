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

from datetime import UTC, datetime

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
    TimeResolutionStatus,
    resolve_place,
    resolve_time_window,
)
from app.ai.forecast_adapter import ForecastCoverageStatus, OpenMeteoAirQualityAdapter
from app.ai.forecast_cache import ForecastCacheService
from app.ai.schemas import ActivityContext, AssistantProposeResponse


async def evaluate_proposal_environment(
    db: Session,
    *,
    outcome: AssistantProposeResponse,
    activity_context: ActivityContext | None,
    household_timezone: str,
    household_coordinates: GeoPoint | None = None,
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

    if not eligibility.eligible:
        return EnvironmentalEvaluationResult(
            status=EvaluationStatus.NOT_NEEDED,
            recommendation=eligibility.reason,
            evaluated_at=now,
        )

    place = resolve_place(
        timezone=household_timezone,
        explicit_location_text=getattr(op, "location", None),
        household_coordinates=household_coordinates,
        household_id=household_id,
    )
    time_window = resolve_time_window(
        timezone=household_timezone,
        scheduled_start=getattr(op, "scheduled_start", None),
        scheduled_end=getattr(op, "scheduled_end", None),
        scheduled_date=getattr(op, "scheduled_date", None),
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
    )

    return evaluate_environmental_advice(
        eligibility=eligibility,
        time_window=time_window,
        fact=cache_res.fact,
        coverage=cache_res.coverage if cache_res.fact is not None else ForecastCoverageStatus.UNAVAILABLE,
        evaluated_at=now,
    )
