import asyncio
from datetime import UTC, datetime, timedelta
import uuid

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.environmental_evaluator import (
    AdviceSeverity,
    EnvironmentalEvaluationResult,
    EvaluationStatus,
    UsAqiCategory,
)
from app.ai.environmental_pipeline import (
    AcceptanceDecision,
    revalidate_environmental_basis_for_acceptance,
)
from app.ai.environmental_resolver import GeoPoint
from app.ai.forecast_adapter import OpenMeteoAirQualityAdapter
from app.ai.forecast_cache import ForecastCacheService
from app.ai.schemas import (
    ActivityCategoryEnum,
    ActivityContext,
    ActivitySettingEnum,
    AssistantProposeResponse,
    CreateActivityPreview,
)
from app.core.database import Base


def _setup_sqlite_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _proposal() -> AssistantProposeResponse:
    return AssistantProposeResponse(
        workflow_id=uuid.uuid4(),
        workflow_revision=1,
        proposal_id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        actor_user_id=uuid.uuid4(),
        expires_at=datetime(2026, 12, 1, 3, 0, tzinfo=UTC),
        operation=CreateActivityPreview(
            title="Morning walk",
            scheduled_start=datetime(2026, 12, 1, 2, 0, tzinfo=UTC),
        ),
    )


def test_acceptance_reuses_fresh_evaluation_without_fetch():
    db = _setup_sqlite_session()
    now = datetime(2026, 11, 28, 17, 0, tzinfo=UTC)
    prior = EnvironmentalEvaluationResult(
        status=EvaluationStatus.EVALUATED,
        official_category=UsAqiCategory.GOOD,
        advice_severity=AdviceSeverity.NONE,
        requires_explicit_review=False,
        aqi_value=30.0,
        recommendation="Good",
        evaluated_at=now,
        valid_until=now + timedelta(minutes=30),
    )
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    async def _run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await revalidate_environmental_basis_for_acceptance(
                db,
                prior_evaluation=prior,
                outcome=_proposal(),
                activity_context=ActivityContext(
                    setting=ActivitySettingEnum.OUTDOOR, category=ActivityCategoryEnum.WALK
                ),
                household_timezone="Asia/Kolkata",
                household_coordinates=GeoPoint(latitude=12.9716, longitude=77.5946),
                cache_service=ForecastCacheService(),
                adapter=OpenMeteoAirQualityAdapter(client=client),
                accepted_at=now + timedelta(minutes=10),
            )

    res = asyncio.run(_run())
    assert res is not None
    assert res.decision == AcceptanceDecision.PROCEED_WITH_APPLY
    assert called is False


def test_acceptance_expired_material_change_requires_re_review():
    db = _setup_sqlite_session()
    now = datetime(2026, 11, 28, 17, 0, tzinfo=UTC)
    prior = EnvironmentalEvaluationResult(
        status=EvaluationStatus.EVALUATED,
        official_category=UsAqiCategory.GOOD,
        advice_severity=AdviceSeverity.NONE,
        requires_explicit_review=False,
        aqi_value=30.0,
        recommendation="Good",
        evaluated_at=now - timedelta(hours=2),
        valid_until=now - timedelta(minutes=5),
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "latitude": 13.0,
                "longitude": 77.6,
                "hourly_units": {"us_aqi": "USAQI"},
                "hourly": {"time": ["2026-12-01T02:00"], "us_aqi": [185]},
            },
        )

    async def _run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await revalidate_environmental_basis_for_acceptance(
                db,
                prior_evaluation=prior,
                outcome=_proposal(),
                activity_context=ActivityContext(
                    setting=ActivitySettingEnum.OUTDOOR, category=ActivityCategoryEnum.WALK
                ),
                household_timezone="Asia/Kolkata",
                household_coordinates=GeoPoint(latitude=12.9716, longitude=77.5946),
                cache_service=ForecastCacheService(),
                adapter=OpenMeteoAirQualityAdapter(client=client),
                accepted_at=now,
            )

    res = asyncio.run(_run())
    assert res is not None
    assert res.decision == AcceptanceDecision.REQUIRE_RE_REVIEW
    assert res.evaluation.advice_severity == AdviceSeverity.HIGH
    assert res.material_change_reason is not None
