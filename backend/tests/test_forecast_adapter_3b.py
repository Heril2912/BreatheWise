import asyncio
from datetime import UTC, datetime
import httpx

from app.ai.environmental_resolver import (
    GeoPoint,
    PlaceResolutionStatus,
    PlaceSource,
    ResolvedPlace,
    ResolvedTimeWindow,
    TimeResolutionStatus,
)
from app.ai.forecast_adapter import (
    ForecastCoverageStatus,
    OpenMeteoAirQualityAdapter,
    normalize_open_meteo_response,
)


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


def test_normalize_valid_and_partial_null_response():
    payload = {
        "latitude": 13.0,
        "longitude": 77.6,
        "hourly_units": {"us_aqi": "USAQI", "pm2_5": "μg/m³", "pm10": "μg/m³"},
        "hourly": {
            "time": ["2026-12-01T02:00", "2026-12-01T03:00"],
            "us_aqi": [65, None],
            "pm2_5": [18.2, None],
            "pm10": [30.1, None],
        },
    }
    res = normalize_open_meteo_response(
        payload=payload,
        requested_location=_sample_place().coordinates,
        time_window=_sample_window(),
        retrieved_at=datetime(2026, 11, 28, 17, 0, tzinfo=UTC),
    )
    assert res.ok is True
    assert res.coverage == ForecastCoverageStatus.COMPLETE
    assert res.fact is not None
    assert res.fact.returned_grid_location == GeoPoint(latitude=13.0, longitude=77.6)
    assert res.fact.variables["us_aqi"] == 65.0
    assert res.fact.issued_at is None


def test_normalize_rejects_length_mismatch():
    payload = {
        "hourly_units": {"us_aqi": "USAQI"},
        "hourly": {
            "time": ["2026-12-01T02:00", "2026-12-01T03:00"],
            "us_aqi": [65],  # mismatch
        },
    }
    res = normalize_open_meteo_response(
        payload=payload,
        requested_location=_sample_place().coordinates,
        time_window=_sample_window(),
        retrieved_at=datetime(2026, 11, 28, 17, 0, tzinfo=UTC),
    )
    assert res.ok is False
    assert res.coverage == ForecastCoverageStatus.UNAVAILABLE


def test_adapter_retries_transient_503_and_sends_no_private_data():
    calls = 0
    captured_params = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls, captured_params
        calls += 1
        captured_params = dict(request.url.params)
        if calls == 1:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "latitude": 13.0,
                "longitude": 77.6,
                "hourly_units": {"us_aqi": "USAQI"},
                "hourly": {
                    "time": ["2026-12-01T02:00"],
                    "us_aqi": [55],
                },
            },
        )

    async def _run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            adapter = OpenMeteoAirQualityAdapter(client=client)
            return await adapter.fetch_forecast(place=_sample_place(), time_window=_sample_window())

    res = asyncio.run(_run())

    assert calls == 2
    assert res.ok is True
    assert set(captured_params.keys()) == {
        "latitude",
        "longitude",
        "hourly",
        "timezone",
        "forecast_days",
    }
