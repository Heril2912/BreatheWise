"""
Shared Persistent Forecast Cache & Per-Process Request Coalescing (Phase 3C).

- Persists normalized ForecastFact snapshots in PostgreSQL/SQLAlchemy.
- Enforces freshness (expires_at) and contract_version on every read.
- Coalesces concurrent equivalent in-flight fetches within the current process.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.environmental_resolver import (
    ForecastFact,
    PlaceResolutionStatus,
    ResolvedPlace,
    ResolvedTimeWindow,
    TimeResolutionStatus,
)
from app.ai.forecast_adapter import (
    DEFAULT_AQI_CONVENTION,
    DEFAULT_FORECAST_DAYS,
    DEFAULT_HOURLY_VARIABLES,
    ForecastCoverageStatus,
    ForecastRetrievalResult,
    OpenMeteoAirQualityAdapter,
)
from app.ai.models import ForecastSnapshot

FORECAST_CACHE_CONTRACT_VERSION = "2026-11-28.v1"


class ForecastCacheResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    cache_hit: bool
    is_stale: bool = False
    coverage: ForecastCoverageStatus
    fact: ForecastFact | None = None
    cache_key: str | None = None
    error_reason: str | None = None


def build_forecast_cache_key(
    *,
    provider_id: str = "open-meteo-air-quality",
    aqi_convention: str = DEFAULT_AQI_CONVENTION,
    latitude: float,
    longitude: float,
    variables: tuple[str, ...] = DEFAULT_HOURLY_VARIABLES,
    forecast_days: int = DEFAULT_FORECAST_DAYS,
) -> str:
    canonical = {
        "v": FORECAST_CACHE_CONTRACT_VERSION,
        "provider": provider_id,
        "aqi": aqi_convention,
        "lat": round(latitude, 4),
        "lon": round(longitude, 4),
        "vars": sorted(variables),
        "days": forecast_days,
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ForecastCacheService:
    """Persistent forecast cache with per-process single-flight coalescing."""

    def __init__(self) -> None:
        self._in_flight: dict[str, asyncio.Task[ForecastRetrievalResult]] = {}

    async def get_or_fetch_forecast(
        self,
        db: Session,
        *,
        place: ResolvedPlace,
        time_window: ResolvedTimeWindow,
        adapter: OpenMeteoAirQualityAdapter | None = None,
        aqi_convention: str = DEFAULT_AQI_CONVENTION,
    ) -> ForecastCacheResult:
        if place.status != PlaceResolutionStatus.RESOLVED or place.coordinates is None:
            return ForecastCacheResult(
                ok=False,
                cache_hit=False,
                coverage=ForecastCoverageStatus.UNAVAILABLE,
                error_reason=place.reason or "Place is not resolved.",
            )
        if time_window.status == TimeResolutionStatus.UNRESOLVED_SCHEDULE:
            return ForecastCacheResult(
                ok=False,
                cache_hit=False,
                coverage=ForecastCoverageStatus.UNAVAILABLE,
                error_reason=time_window.reason or "Schedule is not resolved.",
            )

        key = build_forecast_cache_key(
            aqi_convention=aqi_convention,
            latitude=place.coordinates.latitude,
            longitude=place.coordinates.longitude,
        )
        now = datetime.now(UTC)

        existing = db.execute(
            select(ForecastSnapshot).where(ForecastSnapshot.cache_key == key)
        ).scalar_one_or_none()

        if (
            existing is not None
            and existing.contract_version == FORECAST_CACHE_CONTRACT_VERSION
            and existing.expires_at.replace(tzinfo=UTC) > now
        ):
            try:
                fact = ForecastFact.model_validate(existing.payload_json)
                return ForecastCacheResult(
                    ok=True,
                    cache_hit=True,
                    coverage=ForecastCoverageStatus.PARTIAL
                    if fact.has_gaps
                    else ForecastCoverageStatus.COMPLETE,
                    fact=fact,
                    cache_key=key,
                )
            except Exception:
                pass  # Malformed stored payload falls through to refresh

        # Coalesce equivalent in-flight fetches within this process
        task = self._in_flight.get(key)
        if task is None:
            active_adapter = adapter or OpenMeteoAirQualityAdapter()
            task = asyncio.create_task(
                active_adapter.fetch_forecast(
                    place=place,
                    time_window=time_window,
                    aqi_convention=aqi_convention,
                )
            )
            self._in_flight[key] = task

        try:
            res = await asyncio.shield(task)
        finally:
            if self._in_flight.get(key) is task and task.done():
                self._in_flight.pop(key, None)

        if not res.ok or res.fact is None:
            return ForecastCacheResult(
                ok=False,
                cache_hit=False,
                is_stale=(existing is not None),
                coverage=res.coverage,
                cache_key=key,
                error_reason=res.error_reason,
            )

        payload_dict: dict[str, Any] = res.fact.model_dump(mode="json")
        if existing is None:
            snap = ForecastSnapshot(
                cache_key=key,
                contract_version=FORECAST_CACHE_CONTRACT_VERSION,
                provider_id=res.fact.provider_id,
                aqi_convention=res.fact.aqi_convention,
                requested_lat=res.fact.requested_location.latitude,
                requested_lon=res.fact.requested_location.longitude,
                returned_grid_lat=(
                    res.fact.returned_grid_location.latitude
                    if res.fact.returned_grid_location
                    else None
                ),
                returned_grid_lon=(
                    res.fact.returned_grid_location.longitude
                    if res.fact.returned_grid_location
                    else None
                ),
                payload_json=payload_dict,
                retrieved_at=res.fact.retrieved_at,
                issued_at=res.fact.issued_at,
                expires_at=res.fact.expires_at,
            )
            db.add(snap)
        else:
            existing.contract_version = FORECAST_CACHE_CONTRACT_VERSION
            existing.payload_json = payload_dict
            existing.retrieved_at = res.fact.retrieved_at
            existing.issued_at = res.fact.issued_at
            existing.expires_at = res.fact.expires_at
        db.commit()

        return ForecastCacheResult(
            ok=True,
            cache_hit=False,
            coverage=res.coverage,
            fact=res.fact,
            cache_key=key,
        )


def cleanup_expired_snapshots(db: Session, *, batch_size: int = 100) -> int:
    """Bounded cleanup of expired forecast snapshots."""
    now = datetime.now(UTC)
    ids = (
        db.execute(
            select(ForecastSnapshot.id)
            .where(ForecastSnapshot.expires_at <= now)
            .limit(batch_size)
        )
        .scalars()
        .all()
    )
    if not ids:
        return 0
    res = db.execute(delete(ForecastSnapshot).where(ForecastSnapshot.id.in_(ids)))
    db.commit()
    return int(res.rowcount or 0)
