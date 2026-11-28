from datetime import UTC, date, datetime

from app.ai.environmental_resolver import (
    ForecastFact,
    GeoPoint,
    PlaceResolutionStatus,
    PlaceSource,
    TimeResolutionStatus,
    resolve_place,
    resolve_time_window,
)


def test_place_precedence_and_no_silent_home_fallback():
    home = GeoPoint(latitude=12.9716, longitude=77.5946)
    park = GeoPoint(latitude=12.9762, longitude=77.5929)

    # 1. Explicit coordinates win
    res1 = resolve_place(
        timezone="Asia/Kolkata",
        explicit_location_text="Cubbon Park",
        explicit_coordinates=park,
        household_coordinates=home,
    )
    assert res1.status == PlaceResolutionStatus.RESOLVED
    assert res1.source == PlaceSource.EXPLICIT_ACTIVITY
    assert res1.coordinates == park

    # 2. Unresolved explicit destination must NOT fall back to home
    res2 = resolve_place(
        timezone="Asia/Kolkata",
        explicit_location_text="at the park",
        household_coordinates=home,
    )
    assert res2.status == PlaceResolutionStatus.AMBIGUOUS_LOCATION
    assert res2.coordinates is None

    # 3. Household fallback when no explicit destination is given
    res3 = resolve_place(
        timezone="Asia/Kolkata",
        household_coordinates=home,
        household_id="hh-1",
    )
    assert res3.status == PlaceResolutionStatus.RESOLVED
    assert res3.source == PlaceSource.HOUSEHOLD_AREA
    assert res3.is_approximate is True

    # 4. Missing location
    res4 = resolve_place(timezone="Asia/Kolkata")
    assert res4.status == PlaceResolutionStatus.MISSING_LOCATION


def test_time_resolution_exact_unknown_duration_and_dst_calendar_day():
    # Exact start without end preserves duration_known=False
    t1 = resolve_time_window(
        timezone="Asia/Kolkata",
        scheduled_start=datetime(2026, 12, 1, 8, 0),
    )
    assert t1.status == TimeResolutionStatus.EXACT_START_UNKNOWN_DURATION
    assert t1.duration_known is False
    assert t1.window_end_utc is None

    # DST spring-forward day in America/New_York (2026-03-08 is 23 hours)
    t_dst = resolve_time_window(
        timezone="America/New_York",
        scheduled_date=date(2026, 3, 8),
    )
    assert t_dst.status == TimeResolutionStatus.DATE_ONLY_CALENDAR_DAY
    assert t_dst.duration_known is False
    assert (t_dst.window_end_utc - t_dst.window_start_utc).total_seconds() == 23 * 3600


def test_forecast_fact_contract_missing_values_and_timestamps():
    fact = ForecastFact(
        provider_id="open-meteo",
        requested_location=GeoPoint(latitude=12.9716, longitude=77.5946),
        data_kind="forecast",
        aqi_convention="US_EPA",
        variables={"us_aqi": None, "pm2_5": 18.5},
        units={"us_aqi": "index", "pm2_5": "ug/m3"},
        sample_valid_times=[datetime(2026, 12, 1, 3, 0, tzinfo=UTC)],
        coverage_start=datetime(2026, 12, 1, 0, 0, tzinfo=UTC),
        coverage_end=datetime(2026, 12, 1, 23, 0, tzinfo=UTC),
        has_gaps=True,
        retrieved_at=datetime(2026, 11, 28, 17, 0, tzinfo=UTC),
        expires_at=datetime(2026, 11, 28, 18, 0, tzinfo=UTC),
        attribution="Open-Meteo / CAMS (CC BY 4.0)",
    )
    assert fact.variables["us_aqi"] is None
    assert fact.aqi_convention == "US_EPA"
    assert fact.has_gaps is True
