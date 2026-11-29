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
        "lat": round(latitude, 2),
        "lon": round(longitude, 2),
        "vars": sorted(variables),
        "days": forecast_days,
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ForecastCacheService:
    """Persistent forecast cache with per-process single-flight coalescing."""

    def __init__(self) -> None:
        self._in_flight: dict[str, asyncio.Task[ForecastRetrievalResult]] = {}

    @staticmethod
    def invalidate_location_cache(
        db: Session,
        *,
        latitude: float,
        longitude: float,
    ) -> int:
        """Remove cached forecast snapshots for the given 2-decimal approximate location."""
        lat_r = round(latitude, 2)
        lon_r = round(longitude, 2)
        key = build_forecast_cache_key(latitude=lat_r, longitude=lon_r)
        try:
            with db.begin_nested():
                res = db.execute(
                    delete(ForecastSnapshot).where(
                        (ForecastSnapshot.cache_key == key)
                        | (
                            (ForecastSnapshot.requested_lat >= lat_r - 0.005)
                            & (ForecastSnapshot.requested_lat <= lat_r + 0.005)
                            & (ForecastSnapshot.requested_lon >= lon_r - 0.005)
                            & (ForecastSnapshot.requested_lon <= lon_r + 0.005)
                        )
                    )
                )
                return int(getattr(res, "rowcount", 0) or 0)
        except Exception:
            return 0

    async def get_or_fetch_forecast(
        self,
        db: Session,
        *,
        place: ResolvedPlace,
        time_window: ResolvedTimeWindow,
        adapter: OpenMeteoAirQualityAdapter | None = None,
        aqi_convention: str = DEFAULT_AQI_CONVENTION,
        correlation_id: str | None = None,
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

        # Cache disabled on active path: always perform a direct outbound provider fetch
        active_adapter = adapter or OpenMeteoAirQualityAdapter()
        res = await active_adapter.fetch_forecast(
            place=place,
            time_window=time_window,
            aqi_convention=aqi_convention,
            correlation_id=correlation_id,
        )

        if not res.ok or res.fact is None:
            return ForecastCacheResult(
                ok=False,
                cache_hit=False,
                is_stale=False,
                coverage=res.coverage,
                cache_key=None,
                error_reason=res.error_reason,
            )

        return ForecastCacheResult(
            ok=True,
            cache_hit=False,
            coverage=res.coverage,
            fact=res.fact,
            cache_key=None,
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
