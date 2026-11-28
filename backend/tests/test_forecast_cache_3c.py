import asyncio
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.environmental_resolver import (
    GeoPoint,
    PlaceResolutionStatus,
    PlaceSource,
    ResolvedPlace,
    ResolvedTimeWindow,
    TimeResolutionStatus,
)
from app.ai.forecast_adapter import OpenMeteoAirQualityAdapter
from app.ai.forecast_cache import ForecastCacheService, cleanup_expired_snapshots
from app.core.database import Base


def _setup_sqlite_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _sample_place() -> ResolvedPlace:
    return ResolvedPlace(
        status=PlaceResolutionStatus.RESOLVED,
        source=PlaceSource.HOUSEHOLD_AREA,
        coordinates=GeoPoint(latitude=12.9716, longitude=77.5946),
        timezone="Asia/Kolkata",
    )


def _sample_window() -> ResolvedTimeWindow:
    return ResolvedTimeWindow(
        status=TimeResolutionStatus.EXACT_START_UNKNOWN_DURATION,
        timezone="Asia/Kolkata",
        window_start_utc=datetime(2026, 12, 1, 2, 0, tzinfo=UTC),
        duration_known=False,
    )


def test_persistent_cache_hit_and_restart_reuse():
    db = _setup_sqlite_session()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "latitude": 13.0,
                "longitude": 77.6,
                "hourly_units": {"us_aqi": "USAQI"},
                "hourly": {"time": ["2026-12-01T02:00"], "us_aqi": [60]},
            },
        )

    async def _run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            adapter = OpenMeteoAirQualityAdapter(client=client)
            svc1 = ForecastCacheService()
            r1 = await svc1.get_or_fetch_forecast(
                db, place=_sample_place(), time_window=_sample_window(), adapter=adapter
            )
            assert r1.ok is True and r1.cache_hit is False

            # Simulate service restart with a new ForecastCacheService instance
            svc2 = ForecastCacheService()
            r2 = await svc2.get_or_fetch_forecast(
                db, place=_sample_place(), time_window=_sample_window(), adapter=adapter
            )
            assert r2.ok is True and r2.cache_hit is True

    asyncio.run(_run())
    assert calls == 1


def test_cleanup_expired_snapshots_bounded():
    db = _setup_sqlite_session()
    assert cleanup_expired_snapshots(db, batch_size=10) == 0
