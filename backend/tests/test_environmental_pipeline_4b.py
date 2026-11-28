import asyncio
from datetime import UTC, datetime
import uuid

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.action_policy import ConversationActionDecision, evaluate_conversation_action_policy
from app.ai.environmental_evaluator import AdviceSeverity, EvaluationStatus
from app.ai.environmental_pipeline import evaluate_proposal_environment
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


def _outdoor_create_proposal() -> AssistantProposeResponse:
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


def test_pipeline_high_aqi_requires_explicit_review():
    db = _setup_sqlite_session()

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
            return await evaluate_proposal_environment(
                db,
                outcome=_outdoor_create_proposal(),
                activity_context=ActivityContext(
                    setting=ActivitySettingEnum.OUTDOOR,
                    category=ActivityCategoryEnum.WALK,
                    evidence=["in the park"],
                ),
                household_timezone="Asia/Kolkata",
                household_coordinates=GeoPoint(latitude=12.9716, longitude=77.5946),
                cache_service=ForecastCacheService(),
                adapter=OpenMeteoAirQualityAdapter(client=client),
            )

    eval_res = asyncio.run(_run())
    assert eval_res.status == EvaluationStatus.EVALUATED
    assert eval_res.advice_severity == AdviceSeverity.HIGH
    assert eval_res.requires_explicit_review is True


def test_pipeline_indoor_skips_forecast_lookup():
    db = _setup_sqlite_session()
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    async def _run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await evaluate_proposal_environment(
                db,
                outcome=_outdoor_create_proposal(),
                activity_context=ActivityContext(setting=ActivitySettingEnum.INDOOR),
                household_timezone="Asia/Kolkata",
                household_coordinates=GeoPoint(latitude=12.9716, longitude=77.5946),
                cache_service=ForecastCacheService(),
                adapter=OpenMeteoAirQualityAdapter(client=client),
            )

    eval_res = asyncio.run(_run())
    assert eval_res.status == EvaluationStatus.NOT_NEEDED
    assert called is False
