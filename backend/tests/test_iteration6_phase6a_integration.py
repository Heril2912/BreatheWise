"""
Focused Iteration 6 Phase 6A integration checks for routing boundaries,
update reassessment, bounded upcoming reassessment, lifecycle, and
read-only environmental questions.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
import uuid

import pytest

from app.ai.environmental_evaluator import (
    AdviceSeverity,
    EnvironmentalEvaluationResult,
    EvaluationStatus,
    UsAqiCategory,
)
from app.ai.environmental_pipeline import (
    UPCOMING_HORIZON_DAYS,
    UPCOMING_MAX_ACTIVITIES,
    UPCOMING_MAX_PROVIDER_REQUESTS,
    answer_environmental_question,
    build_conditional_home_guidance,
    classify_environmental_question,
    compute_advice_basis_key,
    evaluate_update_proposal_environment,
    reassess_upcoming_activities,
    should_resurface_dismissed_advice,
)
from app.ai.environmental_resolver import ForecastFact, GeoPoint, PlaceResolutionStatus, PlaceSource, resolve_place
from app.ai.prompt import LMSTUDIO_RESPONSE_SCHEMA
from app.ai.forecast_adapter import ForecastCoverageStatus
from app.ai.forecast_cache import ForecastCacheResult
from app.ai.schemas import (
    ActivityContext,
    ActivitySettingEnum,
    EnvironmentalQuestionKind,
    UpdateActivityPreview,
)


class _StubForecastCache:
    def __init__(self, aqi: float = 125.0, coverage: ForecastCoverageStatus = ForecastCoverageStatus.COMPLETE):
        self.aqi = aqi
        self.coverage = coverage
        self.calls = 0

    async def get_or_fetch_forecast(self, db, *, place, time_window, adapter=None, now=None):
        self.calls += 1
        ref = now or datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
        facts = [
            ForecastFact(
                valid_at=ref + timedelta(hours=i),
                us_aqi=self.aqi,
            )
            for i in range(24)
        ]
        return ForecastCacheResult(
            forecast=SimpleNamespace(
                source="open-meteo",
                aqi_convention="US_EPA",
                latitude=place.latitude or 37.77,
                longitude=place.longitude or -122.42,
                timezone=time_window.timezone,
                retrieved_at=ref,
                coverage=self.coverage,
                facts=facts,
            ),
            from_cache=False,
            expires_at=ref + timedelta(hours=2),
        )


def test_environmental_question_routing_boundaries():
    assert classify_environmental_question("What is tomorrow's weather?") == EnvironmentalQuestionKind.WEATHER
    assert classify_environmental_question("How is the air quality tomorrow morning?") == EnvironmentalQuestionKind.AQI
    assert classify_environmental_question("Is the forecast suitable for an outdoor walk?") == EnvironmentalQuestionKind.SUITABILITY
    assert classify_environmental_question("Should I open the windows?") == EnvironmentalQuestionKind.HOME_GUIDANCE
    assert (
        classify_environmental_question("What can we do at home when outdoor air quality is poor?")
        == EnvironmentalQuestionKind.HOME_GUIDANCE
    )
    # Must NOT intercept explicit scheduling, update, or cancellation
    assert classify_environmental_question("Schedule a walk if tomorrow's air is suitable.") is None
    assert classify_environmental_question("Scheduled outdoor walk tomorrow at 8 a.m.") is None
    assert classify_environmental_question("Move my outdoor walk to Sunday.") is None
    assert classify_environmental_question("Cancel tomorrow's walk.") is None


def test_environmental_read_independent_weather_aqi_and_conditional_guidance():
    cache = _StubForecastCache(aqi=135.0)
    resp = asyncio.run(
        answer_environmental_question(
            db=None,  # type: ignore[arg-type]
            text="Is the forecast suitable for an outdoor walk?",
            question_kind=EnvironmentalQuestionKind.SUITABILITY,
            household_timezone="UTC",
            household_coordinates=GeoPoint(latitude=37.77, longitude=-122.42),
            cache_service=cache,  # type: ignore[arg-type]
            evaluated_at=datetime(2026, 11, 28, 12, 0, tzinfo=UTC),
        )
    )
    assert resp.result_kind == "environmental_read"
    assert resp.weather_available is False
    assert "epa-air-cleaners-home-2024" in resp.evidence_ids
    assert any("If you have an appropriate portable air cleaner" in g for g in resp.home_guidance)

    guidance_no_purifier = build_conditional_home_guidance(purifier_ownership="no")
    assert any("Without a portable air cleaner" in g for g in guidance_no_purifier)


def test_update_proposal_reassessment_triggers_and_skips():
    cache = _StubForecastCache(aqi=160.0)
    desc_only = UpdateActivityPreview(
        target_activity_id=uuid.uuid4(),
        target_version=1,
        before_state={"title": "Morning Walk", "location": "Park"},
        proposed_changes={"description": "Bring water"},
        clear_fields=[],
        evidence=[],
    )
    res_desc = asyncio.run(
        evaluate_update_proposal_environment(
            db=None,  # type: ignore[arg-type]
            op=desc_only,
            activity_context=None,
            household_timezone="UTC",
            cache_service=cache,  # type: ignore[arg-type]
        )
    )
    assert res_desc.status == EvaluationStatus.NOT_NEEDED
    assert cache.calls == 0

    to_indoor = UpdateActivityPreview(
        target_activity_id=uuid.uuid4(),
        target_version=1,
        before_state={"title": "Morning Walk", "location": "Park"},
        proposed_changes={"location": "Home Gym"},
        clear_fields=[],
        evidence=[],
    )
    res_indoor = asyncio.run(
        evaluate_update_proposal_environment(
            db=None,  # type: ignore[arg-type]
            op=to_indoor,
            activity_context=ActivityContext(setting=ActivitySettingEnum.INDOOR),
            household_timezone="UTC",
            cache_service=cache,  # type: ignore[arg-type]
        )
    )
    assert res_indoor.status == EvaluationStatus.NOT_NEEDED
    assert cache.calls == 0


def test_upcoming_reassessment_bounds_and_lifecycle():
    cache = _StubForecastCache(aqi=80.0)
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    activities = [
        SimpleNamespace(
            id=uuid.uuid4(),
            title=f"Walk {i}",
            status="planned",
            location=f"Park {i}",
            scheduled_date=now.date() + timedelta(days=1),
            scheduled_start=None,
            scheduled_end=None,
        )
        for i in range(12)
    ]
    # Add a cancelled activity that must be skipped
    activities.append(
        SimpleNamespace(
            id=uuid.uuid4(),
            title="Cancelled Walk",
            status="cancelled",
            location="Park",
            scheduled_date=now.date() + timedelta(days=1),
            scheduled_start=None,
            scheduled_end=None,
        )
    )

    res = asyncio.run(
        reassess_upcoming_activities(
            db=None,  # type: ignore[arg-type]
            household_id="hh-1",
            activities=activities,
            household_timezone="UTC",
            household_coordinates=GeoPoint(latitude=37.77, longitude=-122.42),
            cache_service=cache,  # type: ignore[arg-type]
            evaluated_at=now,
        )
    )
    assert UPCOMING_HORIZON_DAYS == 5
    assert UPCOMING_MAX_ACTIVITIES == 10
    assert UPCOMING_MAX_PROVIDER_REQUESTS == 4
    assert res.processed_count <= UPCOMING_MAX_ACTIVITIES
    assert res.skipped_count >= 1
    assert res.limited_count >= 2

    base = EnvironmentalEvaluationResult(
        status=EvaluationStatus.EVALUATED,
        official_category=UsAqiCategory.MODERATE,
        advice_severity=AdviceSeverity.LOW,
        requires_explicit_review=False,
        aqi_value=75.0,
        recommendation="Moderate",
        evaluated_at=now,
    )
    same = base.model_copy(update={"aqi_value": 78.0, "evaluated_at": now + timedelta(hours=1)})
    material = base.model_copy(
        update={
            "official_category": UsAqiCategory.UNHEALTHY,
            "advice_severity": AdviceSeverity.HIGH,
            "requires_explicit_review": True,
            "aqi_value": 160.0,
        }
    )
    assert compute_advice_basis_key(household_id="hh-1", target_id="a-1", evaluation=base) == compute_advice_basis_key(
        household_id="hh-1", target_id="a-1", evaluation=same
    )
    assert should_resurface_dismissed_advice(base, same)[0] is False
    assert should_resurface_dismissed_advice(base, material)[0] is True


def test_lmstudio_schema_requires_activity_setting_and_resolve_place_precedence():
    req = LMSTUDIO_RESPONSE_SCHEMA["schema"]["properties"]["operations"]["items"]["required"]
    assert "activity_setting" in req
    assert "activity_setting_evidence" in req

    # Precedence: user device fallback beats household default, but explicit destination never falls back
    dev_pt = GeoPoint(latitude=37.77, longitude=-122.42)
    hh_pt = GeoPoint(latitude=34.05, longitude=-118.24)
    resolved_dev = resolve_place(
        timezone="UTC",
        user_device_coordinates=dev_pt,
        household_coordinates=hh_pt,
    )
    assert resolved_dev.status == PlaceResolutionStatus.RESOLVED
    assert resolved_dev.source == PlaceSource.USER_DEVICE

    resolved_hh = resolve_place(
        timezone="UTC",
        user_device_coordinates=None,
        household_coordinates=hh_pt,
    )
    assert resolved_hh.status == PlaceResolutionStatus.RESOLVED
    assert resolved_hh.source == PlaceSource.HOUSEHOLD_AREA

    ambiguous = resolve_place(
        timezone="UTC",
        explicit_location_text="Golden Gate Park",
        user_device_coordinates=dev_pt,
        household_coordinates=hh_pt,
    )
    assert ambiguous.status == PlaceResolutionStatus.AMBIGUOUS_LOCATION


def test_speech_formatter_brief_aqi_warnings_and_unavailable():
    from app.ai.schemas import AssistantEnvironmentalReadResponse, AssistantProposeResponse, CreateActivityPreview
    from app.ai.speech_formatter import SpeechFormatter

    now = datetime(2026, 11, 29, 8, 0, tzinfo=UTC)
    prop = AssistantProposeResponse(
        workflow_id=uuid.uuid4(),
        workflow_revision=1,
        proposal_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        operation=CreateActivityPreview(
            title="Outdoor Walk",
            scheduled_start=now,
            evidence=[],
        ),
        expires_at=now + timedelta(minutes=15),
        environmental_review=EnvironmentalEvaluationResult(
            status=EvaluationStatus.EVALUATED,
            official_category=UsAqiCategory.UNHEALTHY,
            advice_severity=AdviceSeverity.HIGH,
            requires_explicit_review=True,
            aqi_value=165.0,
            recommendation="Unhealthy air quality.",
            evaluated_at=now,
        ),
    )
    sp = SpeechFormatter.format_proposal(prop, tz_name="UTC")
    assert sp is not None
    assert "unhealthy" in sp.text.lower()
    assert "165" not in sp.text
    assert "open-meteo" not in sp.text.lower()

    prop_haz = prop.model_copy(
        update={
            "environmental_review": prop.environmental_review.model_copy(
                update={"official_category": UsAqiCategory.HAZARDOUS, "aqi_value": 350.0}
            )
        }
    )
    sp_haz = SpeechFormatter.format_proposal(prop_haz, tz_name="UTC")
    assert sp_haz is not None
    assert "hazardous" in sp_haz.text.lower()
    assert "350" not in sp_haz.text

    env_unavail = AssistantEnvironmentalReadResponse(
        question_kind=EnvironmentalQuestionKind.AQI,
        aqi_available=False,
        weather_available=False,
        assistant_message="Air quality forecast data is currently unavailable.",
    )
    sp_unavail = SpeechFormatter.format_environmental_read(env_unavail)
    assert "couldn't check" in sp_unavail.text.lower()


def test_deterministic_environmental_speech_categories_and_dates():
    from app.ai.environmental_resolver import TimeResolutionStatus
    from app.ai.speech_formatter import SpeechFormatter

    now = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)
    cases = [
        (UsAqiCategory.GOOD, "good"),
        (UsAqiCategory.MODERATE, "moderate"),
        (UsAqiCategory.UNHEALTHY_FOR_SENSITIVE_GROUPS, "unhealthy for sensitive groups"),
        (UsAqiCategory.UNHEALTHY, "unhealthy"),
        (UsAqiCategory.VERY_UNHEALTHY, "very unhealthy"),
        (UsAqiCategory.HAZARDOUS, "hazardous"),
    ]
    for cat, expected_phrase in cases:
        ev = EnvironmentalEvaluationResult(
            status=EvaluationStatus.EVALUATED,
            official_category=cat,
            advice_severity=AdviceSeverity.HIGH,
            requires_explicit_review=(cat != UsAqiCategory.GOOD),
            aqi_value=200.0,
            time_precision=TimeResolutionStatus.EXACT_START_UNKNOWN_DURATION,
            sample_offset_minutes=30,
            recommendation="Check.",
            evaluated_at=now,
        )
        out = SpeechFormatter.format_environmental_speech_summary(
            ev,
            activity_title="Morning Walk",
            scheduled_start=datetime(2026, 11, 30, 8, 0),
            tz_name="Asia/Kolkata",
            now=now,
        )
        assert out is not None
        assert expected_phrase in out.lower()
        assert "around" in out.lower()
        assert "tomorrow morning" in out.lower()
        assert "200" not in out

    # Specific date formatting
    ev_exact = EnvironmentalEvaluationResult(
        status=EvaluationStatus.EVALUATED,
        official_category=UsAqiCategory.UNHEALTHY,
        advice_severity=AdviceSeverity.HIGH,
        requires_explicit_review=True,
        aqi_value=165.0,
        time_precision=TimeResolutionStatus.KNOWN_INTERVAL,
        sample_offset_minutes=0,
        recommendation="Unhealthy.",
        evaluated_at=now,
    )
    out_date = SpeechFormatter.format_environmental_speech_summary(
        ev_exact,
        activity_title="Walk",
        scheduled_start=datetime(2026, 12, 2, 10, 0),
        tz_name="Asia/Kolkata",
        now=now,
    )
    assert out_date is not None
    assert "during your walk on december 2" in out_date.lower()
