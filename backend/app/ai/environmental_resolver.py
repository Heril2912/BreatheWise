"""
Deterministic Place/Time Resolution & Normalized Forecast Contracts (Phase 3A).

Pure backend foundation:
- Resolves authorized place and timezone-aware temporal windows.
- Never calls external geocoding or forecast APIs.
- Never fabricates coordinates, durations, or AQI values.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from enum import Enum
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field


class PlaceResolutionStatus(str, Enum):
    RESOLVED = "resolved"
    MISSING_LOCATION = "missing_location"
    AMBIGUOUS_LOCATION = "ambiguous_location"


class PlaceSource(str, Enum):
    EXPLICIT_ACTIVITY = "explicit_activity"
    CONFIRMED_WORKFLOW = "confirmed_workflow"
    USER_DEVICE = "user_device"
    HOUSEHOLD_AREA = "household_area"
    NONE = "none"


class GeoPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)


class ResolvedPlace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: PlaceResolutionStatus
    source: PlaceSource = PlaceSource.NONE
    source_ref: str | None = None
    coordinates: GeoPoint | None = None
    label: str | None = None
    timezone: str
    is_approximate: bool = False
    reason: str | None = None


class TimeResolutionStatus(str, Enum):
    KNOWN_INTERVAL = "known_interval"
    EXACT_START_UNKNOWN_DURATION = "exact_start_unknown_duration"
    DATE_ONLY_CALENDAR_DAY = "date_only_calendar_day"
    UNRESOLVED_SCHEDULE = "unresolved_schedule"


class ResolvedTimeWindow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: TimeResolutionStatus
    timezone: str
    local_date: date | None = None
    window_start_utc: datetime | None = None
    window_end_utc: datetime | None = None
    duration_known: bool = False
    reason: str | None = None


class ForecastFact(BaseModel):
    """Normalized, provider-independent environmental forecast fact."""

    model_config = ConfigDict(extra="forbid")
    provider_id: str
    model_id: str | None = None
    requested_location: GeoPoint
    returned_grid_location: GeoPoint | None = None
    data_kind: Literal["forecast", "observation", "model_estimate"]
    aqi_convention: str
    variables: dict[str, float | None] = Field(default_factory=dict)
    units: dict[str, str] = Field(default_factory=dict)
    sample_valid_times: list[datetime] = Field(default_factory=list)
    coverage_start: datetime
    coverage_end: datetime
    has_gaps: bool = False
    retrieved_at: datetime
    issued_at: datetime | None = None
    expires_at: datetime
    attribution: str
    limitations: list[str] = Field(default_factory=list)


def resolve_place(
    *,
    timezone: str,
    explicit_location_text: str | None = None,
    explicit_coordinates: GeoPoint | None = None,
    confirmed_workflow_coordinates: GeoPoint | None = None,
    confirmed_workflow_label: str | None = None,
    user_device_coordinates: GeoPoint | None = None,
    user_device_label: str | None = None,
    household_coordinates: GeoPoint | None = None,
    household_label: str | None = None,
    household_id: str | None = None,
) -> ResolvedPlace:
    """
    Resolve place deterministically using strict precedence:
    1. Explicit permitted activity place (coordinates).
    2. Confirmed place from the same active workflow.
    3. User device-derived fallback (when enabled, approximate).
    4. Authorized household area (only when no unresolved explicit destination was given).
    5. Unresolved/ambiguous.
    """
    if explicit_coordinates is not None:
        return ResolvedPlace(
            status=PlaceResolutionStatus.RESOLVED,
            source=PlaceSource.EXPLICIT_ACTIVITY,
            coordinates=explicit_coordinates,
            label=explicit_location_text,
            timezone=timezone,
            is_approximate=False,
        )

    if explicit_location_text and explicit_location_text.strip():
        return ResolvedPlace(
            status=PlaceResolutionStatus.AMBIGUOUS_LOCATION,
            source=PlaceSource.NONE,
            label=explicit_location_text.strip(),
            timezone=timezone,
            reason="Explicit destination has no verified coordinates; cannot fall back to household area.",
        )

    if confirmed_workflow_coordinates is not None:
        return ResolvedPlace(
            status=PlaceResolutionStatus.RESOLVED,
            source=PlaceSource.CONFIRMED_WORKFLOW,
            coordinates=confirmed_workflow_coordinates,
            label=confirmed_workflow_label,
            timezone=timezone,
            is_approximate=True,
        )

    if user_device_coordinates is not None:
        return ResolvedPlace(
            status=PlaceResolutionStatus.RESOLVED,
            source=PlaceSource.USER_DEVICE,
            coordinates=user_device_coordinates,
            label=user_device_label or "Approximate device area (fallback)",
            timezone=timezone,
            is_approximate=True,
        )

    if household_coordinates is not None:
        return ResolvedPlace(
            status=PlaceResolutionStatus.RESOLVED,
            source=PlaceSource.HOUSEHOLD_AREA,
            source_ref=household_id,
            coordinates=household_coordinates,
            label=household_label,
            timezone=timezone,
            is_approximate=True,
        )

    return ResolvedPlace(
        status=PlaceResolutionStatus.MISSING_LOCATION,
        source=PlaceSource.NONE,
        timezone=timezone,
        reason="No verified activity or household coordinates available.",
    )


def resolve_time_window(
    *,
    timezone: str,
    scheduled_start: datetime | None = None,
    scheduled_end: datetime | None = None,
    scheduled_date: date | None = None,
) -> ResolvedTimeWindow:
    """
    Resolve schedule into UTC retrieval boundaries without inventing duration
    or turning date-only activities into midnight.
    """
    try:
        tz = ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        return ResolvedTimeWindow(
            status=TimeResolutionStatus.UNRESOLVED_SCHEDULE,
            timezone=timezone,
            reason=f"Invalid timezone: {timezone}",
        )

    if scheduled_start is not None:
        start_utc = (
            scheduled_start.replace(tzinfo=tz).astimezone(UTC)
            if scheduled_start.tzinfo is None
            else scheduled_start.astimezone(UTC)
        )
        local_dt = start_utc.astimezone(tz)
        if scheduled_end is not None:
            end_utc = (
                scheduled_end.replace(tzinfo=tz).astimezone(UTC)
                if scheduled_end.tzinfo is None
                else scheduled_end.astimezone(UTC)
            )
            if end_utc <= start_utc:
                return ResolvedTimeWindow(
                    status=TimeResolutionStatus.UNRESOLVED_SCHEDULE,
                    timezone=timezone,
                    reason="Scheduled end time must be after start time.",
                )
            return ResolvedTimeWindow(
                status=TimeResolutionStatus.KNOWN_INTERVAL,
                timezone=timezone,
                local_date=local_dt.date(),
                window_start_utc=start_utc,
                window_end_utc=end_utc,
                duration_known=True,
            )
        return ResolvedTimeWindow(
            status=TimeResolutionStatus.EXACT_START_UNKNOWN_DURATION,
            timezone=timezone,
            local_date=local_dt.date(),
            window_start_utc=start_utc,
            window_end_utc=None,
            duration_known=False,
        )

    if scheduled_date is not None:
        day_start_local = datetime.combine(scheduled_date, time.min, tzinfo=tz)
        next_day_local = datetime.combine(scheduled_date + timedelta(days=1), time.min, tzinfo=tz)
        return ResolvedTimeWindow(
            status=TimeResolutionStatus.DATE_ONLY_CALENDAR_DAY,
            timezone=timezone,
            local_date=scheduled_date,
            window_start_utc=day_start_local.astimezone(UTC),
            window_end_utc=next_day_local.astimezone(UTC),
            duration_known=False,
        )

    return ResolvedTimeWindow(
        status=TimeResolutionStatus.UNRESOLVED_SCHEDULE,
        timezone=timezone,
        reason="No scheduled start or date provided.",
    )
