"""
Live Air-Quality Forecast Adapter & Bounded Retrieval (Phase 3B).

Consumes ResolvedPlace + ResolvedTimeWindow and returns ForecastRetrievalResult
with normalized ForecastFact and deterministic coverage assessment.
Never sends private household/conversation data.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict

from app.ai.environmental_resolver import (
    ForecastFact,
    GeoPoint,
    PlaceResolutionStatus,
    ResolvedPlace,
    ResolvedTimeWindow,
    TimeResolutionStatus,
)
from app.core.config import settings

logger = logging.getLogger(__name__)

OPEN_METEO_AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
DEFAULT_AQI_CONVENTION = "US_EPA"
DEFAULT_AQI_VARIABLE = "us_aqi"
DEFAULT_HOURLY_VARIABLES = ("us_aqi", "pm2_5", "pm10")
DEFAULT_FORECAST_DAYS = 5
DEFAULT_FRESHNESS_TTL = timedelta(hours=1)
DEFAULT_TIMEOUT = httpx.Timeout(8.0, connect=3.0, read=5.0)
MAX_ATTEMPTS = 2
RETRYABLE_STATUS_CODES = {429, 502, 503, 504}


class ForecastCoverageStatus(str, Enum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    UNAVAILABLE = "unavailable"


class ForecastRetrievalResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    coverage: ForecastCoverageStatus
    fact: ForecastFact | None = None
    error_reason: str | None = None


def _parse_utc_timestamp(raw_ts: str) -> datetime:
    dt = datetime.fromisoformat(raw_ts)
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def normalize_open_meteo_response(
    *,
    payload: dict[str, Any],
    requested_location: GeoPoint,
    time_window: ResolvedTimeWindow,
    retrieved_at: datetime,
    aqi_convention: str = DEFAULT_AQI_CONVENTION,
    required_variable: str = DEFAULT_AQI_VARIABLE,
) -> ForecastRetrievalResult:
    """Validate and normalize an Open-Meteo Air Quality JSON response."""
    hourly = payload.get("hourly")
    hourly_units = payload.get("hourly_units")
    if not isinstance(hourly, dict) or not isinstance(hourly_units, dict):
        return ForecastRetrievalResult(
            ok=False,
            coverage=ForecastCoverageStatus.UNAVAILABLE,
            error_reason="Malformed provider response: missing 'hourly' or 'hourly_units'.",
        )

    raw_times = hourly.get("time")
    if not isinstance(raw_times, list) or not raw_times:
        return ForecastRetrievalResult(
            ok=False,
            coverage=ForecastCoverageStatus.UNAVAILABLE,
            error_reason="Malformed provider response: empty or missing 'hourly.time'.",
        )

    try:
        valid_times = [_parse_utc_timestamp(str(t)) for t in raw_times]
    except ValueError:
        return ForecastRetrievalResult(
            ok=False,
            coverage=ForecastCoverageStatus.UNAVAILABLE,
            error_reason="Malformed provider response: invalid timestamp in 'hourly.time'.",
        )

    if len(valid_times) != len(set(valid_times)) or valid_times != sorted(valid_times):
        return ForecastRetrievalResult(
            ok=False,
            coverage=ForecastCoverageStatus.UNAVAILABLE,
            error_reason="Malformed provider response: duplicate or out-of-order timestamps.",
        )

    # Validate array lengths for all returned variables
    for var_name in DEFAULT_HOURLY_VARIABLES:
        arr = hourly.get(var_name)
        if arr is not None and (not isinstance(arr, list) or len(arr) != len(valid_times)):
            return ForecastRetrievalResult(
                ok=False,
                coverage=ForecastCoverageStatus.UNAVAILABLE,
                error_reason=f"Malformed provider response: length mismatch for '{var_name}'.",
            )

    req_arr = hourly.get(required_variable)
    if req_arr is None:
        return ForecastRetrievalResult(
            ok=False,
            coverage=ForecastCoverageStatus.UNAVAILABLE,
            error_reason=f"Provider response missing required variable '{required_variable}'.",
        )

    # Assess coverage against requested time_window
    if time_window.window_start_utc is not None:
        win_start = time_window.window_start_utc
        win_end = time_window.window_end_utc or (win_start + timedelta(hours=1))
        matching_indices = [
            i for i, ts in enumerate(valid_times) if win_start <= ts < win_end
        ]
    else:
        matching_indices = list(range(len(valid_times)))

    if not matching_indices:
        return ForecastRetrievalResult(
            ok=False,
            coverage=ForecastCoverageStatus.UNAVAILABLE,
            error_reason="Requested time window is outside returned forecast horizon.",
        )

    non_null_indices = [i for i in matching_indices if req_arr[i] is not None]
    if not non_null_indices:
        coverage = ForecastCoverageStatus.UNAVAILABLE
    elif len(non_null_indices) < len(matching_indices):
        coverage = ForecastCoverageStatus.PARTIAL
    else:
        coverage = ForecastCoverageStatus.COMPLETE

    # Pick representative sample value (first non-null in window) without fabricating 0
    first_idx = non_null_indices[0] if non_null_indices else matching_indices[0]
    variables: dict[str, float | None] = {}
    units: dict[str, str] = {}
    for var_name in DEFAULT_HOURLY_VARIABLES:
        arr = hourly.get(var_name)
        if isinstance(arr, list):
            val = arr[first_idx]
            variables[var_name] = float(val) if val is not None else None
        if var_name in hourly_units:
            units[var_name] = str(hourly_units[var_name])

    ret_lat = payload.get("latitude")
    ret_lon = payload.get("longitude")
    returned_grid = (
        GeoPoint(latitude=float(ret_lat), longitude=float(ret_lon))
        if ret_lat is not None and ret_lon is not None
        else None
    )

    fact = ForecastFact(
        provider_id="open-meteo-air-quality",
        model_id=None,
        requested_location=requested_location,
        returned_grid_location=returned_grid,
        data_kind="forecast",
        aqi_convention=aqi_convention,
        variables=variables,
        units=units,
        sample_valid_times=[valid_times[i] for i in matching_indices],
        coverage_start=valid_times[0],
        coverage_end=valid_times[-1],
        has_gaps=(coverage != ForecastCoverageStatus.COMPLETE),
        retrieved_at=retrieved_at,
        issued_at=None,
        expires_at=retrieved_at + DEFAULT_FRESHNESS_TTL,
        attribution="Open-Meteo / Copernicus Atmosphere Monitoring Service (CAMS) (CC BY 4.0)",
        limitations=["Hourly model output; grid-averaged values."],
    )

    return ForecastRetrievalResult(
        ok=(coverage != ForecastCoverageStatus.UNAVAILABLE),
        coverage=coverage,
        fact=fact,
        error_reason=None if coverage != ForecastCoverageStatus.UNAVAILABLE else "All samples in requested window are null.",
    )


class OpenMeteoAirQualityAdapter:
    """Bounded async HTTP adapter for Open-Meteo Air Quality API."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client

    async def fetch_forecast(
        self,
        *,
        place: ResolvedPlace,
        time_window: ResolvedTimeWindow,
        aqi_convention: str = DEFAULT_AQI_CONVENTION,
        correlation_id: str | None = None,
    ) -> ForecastRetrievalResult:
        if place.status != PlaceResolutionStatus.RESOLVED or place.coordinates is None:
            return ForecastRetrievalResult(
                ok=False,
                coverage=ForecastCoverageStatus.UNAVAILABLE,
                error_reason=place.reason or "Place is not resolved.",
            )

        if time_window.status == TimeResolutionStatus.UNRESOLVED_SCHEDULE:
            return ForecastRetrievalResult(
                ok=False,
                coverage=ForecastCoverageStatus.UNAVAILABLE,
                error_reason=time_window.reason or "Schedule is not resolved.",
            )

        params = {
            "latitude": round(place.coordinates.latitude, 4),
            "longitude": round(place.coordinates.longitude, 4),
            "hourly": ",".join(DEFAULT_HOURLY_VARIABLES),
            "timezone": "UTC",
            "forecast_days": DEFAULT_FORECAST_DAYS,
        }

        cid = correlation_id or "no-cid"
        coord_diag = (
            f" req_lat={params['latitude']} req_lon={params['longitude']}"
            if settings.AQI_DIAGNOSTIC_LOGS
            else ""
        )

        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=DEFAULT_TIMEOUT)
        try:
            last_error: str | None = None
            for attempt in range(1, MAX_ATTEMPTS + 1):
                t0 = time.perf_counter()
                logger.info(
                    "AQI_FETCH_START correlation_id=%s provider=open-meteo-air-quality attempt=%d%s",
                    cid,
                    attempt,
                    coord_diag,
                )
                try:
                    resp = await client.get(OPEN_METEO_AIR_QUALITY_URL, params=params)
                    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    if resp.status_code == 200:
                        payload = resp.json()
                        norm = normalize_open_meteo_response(
                            payload=payload,
                            requested_location=place.coordinates,
                            time_window=time_window,
                            retrieved_at=datetime.now(UTC),
                            aqi_convention=aqi_convention,
                        )
                        if norm.ok and norm.fact is not None:
                            grid_diag = ""
                            if settings.AQI_DIAGNOSTIC_LOGS and norm.fact.returned_grid_location is not None:
                                grid_diag = (
                                    f" grid_lat={norm.fact.returned_grid_location.latitude}"
                                    f" grid_lon={norm.fact.returned_grid_location.longitude}"
                                )
                            sample_t = (
                                norm.fact.sample_valid_times[0].isoformat()
                                if norm.fact.sample_valid_times
                                else "none"
                            )
                            logger.info(
                                "AQI_FETCH_OK correlation_id=%s status=200 elapsed_ms=%s coverage=%s sample_time=%s us_aqi=%s source=%s%s",
                                cid,
                                elapsed_ms,
                                norm.coverage.value,
                                sample_t,
                                norm.fact.variables.get("us_aqi"),
                                norm.fact.provider_id,
                                grid_diag,
                            )
                        else:
                            logger.warning(
                                "AQI_FETCH_FAILED correlation_id=%s status=200 elapsed_ms=%s error=%s",
                                cid,
                                elapsed_ms,
                                norm.error_reason,
                            )
                        return norm
                    logger.warning(
                        "AQI_FETCH_FAILED correlation_id=%s status=%d elapsed_ms=%s attempt=%d",
                        cid,
                        resp.status_code,
                        elapsed_ms,
                        attempt,
                    )
                    if resp.status_code in RETRYABLE_STATUS_CODES and attempt < MAX_ATTEMPTS:
                        await asyncio.sleep(0.1)
                        continue
                    return ForecastRetrievalResult(
                        ok=False,
                        coverage=ForecastCoverageStatus.UNAVAILABLE,
                        error_reason=f"Provider returned HTTP {resp.status_code}.",
                    )
                except (httpx.TimeoutException, httpx.ConnectError) as exc:
                    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
                    last_error = f"Provider request failed: {type(exc).__name__}"
                    logger.warning(
                        "AQI_FETCH_FAILED correlation_id=%s error=%s elapsed_ms=%s attempt=%d",
                        cid,
                        type(exc).__name__,
                        elapsed_ms,
                        attempt,
                    )
                    if attempt < MAX_ATTEMPTS:
                        await asyncio.sleep(0.1)
                        continue
            return ForecastRetrievalResult(
                ok=False,
                coverage=ForecastCoverageStatus.UNAVAILABLE,
                error_reason=last_error or "Provider request failed.",
            )
        finally:
            if owns_client:
                await client.aclose()


async def retrieve_air_quality_forecast(
    *,
    place: ResolvedPlace,
    time_window: ResolvedTimeWindow,
    client: httpx.AsyncClient | None = None,
) -> ForecastRetrievalResult:
    """Internal service entry point for Phase 3C and future pre-apply evaluation."""
    adapter = OpenMeteoAirQualityAdapter(client=client)
    return await adapter.fetch_forecast(place=place, time_window=time_window)
