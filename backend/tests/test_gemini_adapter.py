"""
Focused security, contract, and resilience tests for the Gemini Developer API adapter
and process-local admission guardrails (mocked SDK boundary).
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from pydantic import SecretStr

from app.ai.adapter import (
    GeminiAdapter,
    LMStudioAdapter,
    create_interpretation_adapter,
    translate_schema_for_gemini,
)
from app.ai.exceptions import (
    ProviderAuthenticationError,
    ProviderBudgetExceededError,
    ProviderBusyError,
    ProviderDisabledError,
    ProviderModelNotFoundError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.guardrails import AIAdmissionGuard, is_placeholder_secret
from app.ai.prompt import LMSTUDIO_RESPONSE_SCHEMA
from app.ai.schemas import (
    CandidateActivitySummary,
    InterpretationContextEnvelope,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawQueryDecision,
)
from app.ai.service import InterpretationService
from app.core.config import Settings
from app.main import app
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum

_TEST_SECRET = "AIzaFakeSecretKeyForUnitTestsOnly987654321"


def _make_settings(**overrides) -> Settings:
    defaults = {
        "LLM_PROVIDER": "gemini",
        "AI_INTERPRETATION_ENABLED": True,
        "GEMINI_ENABLED": True,
        "GEMINI_API_KEY": SecretStr(_TEST_SECRET),
        "GEMINI_MODEL": "gemini-3.8-flash",
        "GEMINI_BASE_URL": "https://generativelanguage.googleapis.com",
        "GEMINI_THINKING_LEVEL": "low",
        "GEMINI_REQUEST_TIMEOUT_SECONDS": 2.0,
        "GEMINI_TOTAL_TIMEOUT_SECONDS": 5.0,
        "GEMINI_MAX_RETRIES": 1,
        "GEMINI_MAX_INPUT_CHARS": 500,
        "GEMINI_MAX_OUTPUT_TOKENS": 1024,
        "GEMINI_MAX_CANDIDATES": 5,
        "AI_MAX_CONCURRENT_REQUESTS": 2,
        "AI_MAX_QUEUE_WAIT_SECONDS": 0.5,
        "AI_USER_REQUESTS_PER_MINUTE": 10,
        "AI_HOUSEHOLD_REQUESTS_PER_MINUTE": 20,
        "AI_DAILY_REQUEST_BUDGET": 100,
        "AI_DAILY_TOKEN_BUDGET": 50000,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _make_context(user_text: str = "Schedule an outdoor morning walk tomorrow at 8 am") -> InterpretationContextEnvelope:
    cand_id = uuid.UUID("11111111-1111-1111-1111-111111111111")
    return InterpretationContextEnvelope(
        user_text=user_text,
        timezone="Asia/Kolkata",
        request_timestamp=datetime(2026, 11, 29, 9, 0, tzinfo=UTC),
        candidates=[
            CandidateActivitySummary(
                id=cand_id,
                version=1,
                title="Evening yoga",
                status=ActivityStatusEnum.PLANNED,
                scheduled_date=datetime(2026, 11, 29, 18, 0, tzinfo=UTC).date(),
                subject_type=SubjectTypeEnum.ADULT,
            )
        ],
    )


def _mock_genai_response(
    text: str,
    *,
    finish_reason: str = "STOP",
    block_reason: str | None = None,
    prompt_tokens: int = 120,
    candidates_tokens: int = 45,
    thoughts_tokens: int = 15,
    total_tokens: int = 180,
) -> SimpleNamespace:
    part = SimpleNamespace(text=text, thought=False)
    candidate = SimpleNamespace(
        finish_reason=finish_reason,
        content=SimpleNamespace(parts=[part]),
    )
    return SimpleNamespace(
        prompt_feedback=SimpleNamespace(block_reason=block_reason) if block_reason else None,
        candidates=[candidate],
        text=text,
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt_tokens,
            candidates_token_count=candidates_tokens,
            thoughts_token_count=thoughts_tokens,
            total_token_count=total_tokens,
        ),
    )


def _mock_client_with_side_effect(side_effect) -> MagicMock:
    client = MagicMock()
    client.aio = MagicMock()
    client.aio.models = MagicMock()
    client.aio.models.generate_content = AsyncMock(side_effect=side_effect)
    client.aio.aclose = AsyncMock()
    return client


def test_translate_schema_for_gemini_strips_unsupported_and_preserves_constraints():
    cand_id = "11111111-1111-1111-1111-111111111111"
    translated = translate_schema_for_gemini(
        LMSTUDIO_RESPONSE_SCHEMA["schema"],
        candidate_ids=[cand_id],
    )
    assert translated["type"] == "object"
    assert "maxLength" not in str(translated)
    assert "minLength" not in str(translated)
    op_props = translated["properties"]["operations"]["items"]["properties"]
    assert op_props["target_activity_id"] == {
        "anyOf": [{"type": "string", "enum": [cand_id]}, {"type": "null"}]
    }
    assert op_props["activity_setting"] == {
        "anyOf": [{"type": "string", "enum": ["outdoor", "indoor", "unknown"]}, {"type": "null"}]
    }


def test_settings_security_guards_reject_unsafe_overrides():
    with pytest.raises(ValueError, match="GEMINI_BASE_URL"):
        _make_settings(GEMINI_BASE_URL="https://evil.example.com")

    with pytest.raises(ValueError, match="latest"):
        _make_settings(GEMINI_MODEL="gemini-latest")

    with pytest.raises(ValueError, match="GEMINI_THINKING_LEVEL"):
        _make_settings(GEMINI_THINKING_LEVEL="minimal")

    with pytest.raises(ValueError, match="GEMINI_MAX_RETRIES"):
        _make_settings(GEMINI_MAX_RETRIES=3)

    with pytest.raises(ValueError, match="GEMINI_TOTAL_TIMEOUT_SECONDS"):
        _make_settings(GEMINI_TOTAL_TIMEOUT_SECONDS=35.0)


def test_provider_factory_selects_explicit_provider():
    assert isinstance(create_interpretation_adapter(_make_settings(LLM_PROVIDER="gemini")), GeminiAdapter)
    assert isinstance(create_interpretation_adapter(_make_settings(LLM_PROVIDER="lmstudio")), LMStudioAdapter)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.parametrize(
    ("raw_json", "user_text", "expected_cls"),
    [
        (
            ('{"decision": "propose", "assistant_message": "Drafted an outdoor morning walk.", '
            '"operations": [{"operation": "create_activity", "title": "Morning walk", '
            '"schedule_type": "exact_time", "scheduled_start": "2026-11-30T08:00:00+05:30", '
            '"activity_setting": "outdoor", "activity_category": "walk", '
            '"activity_setting_evidence": "outdoor morning walk", '
            '"evidence": [{"quote": "outdoor morning walk tomorrow at 8 am"}]}]}'),
            "Schedule an outdoor morning walk tomorrow at 8 am",
            RawProposeDecision,
        ),
        (
            ('{"decision": "propose", "assistant_message": "Prepared cancellation for Evening yoga.", '
            '"operations": [{"operation": "cancel_activity", '
            '"target_activity_id": "11111111-1111-1111-1111-111111111111", '
            '"activity_setting": "unknown", "activity_setting_evidence": null, '
            '"evidence": [{"quote": "Cancel Evening yoga"}]}]}'),
            "Cancel Evening yoga",
            RawProposeDecision,
        ),
        (
            ('{"decision": "query", "assistant_message": "Checking your schedule.", '
            '"query_operation": {"operation": "query_activities", "target_date": "2026-11-30", '
            '"evidence": [{"quote": "tomorrow"}]}}'),
            "What do I have scheduled tomorrow?",
            RawQueryDecision,
        ),
        (
            ('{"decision": "clarify", "question": "Which day would you like to walk?", '
            '"assistant_message": "Which day would you like to walk?"}'),
            "Schedule a walk",
            RawClarifyDecision,
        ),
        (
            ('{"decision": "no_action", "assistant_message": "Hello! How can I help today?", '
            '"reason": "Greeting"}'),
            "Hello there!",
            RawNoActionDecision,
        ),
    ],
)
@pytest.mark.anyio
async def test_valid_gemini_outputs_map_to_internal_envelope(raw_json, user_text, expected_cls):
    cfg = _make_settings()
    client = _mock_client_with_side_effect([_mock_genai_response(raw_json)])
    adapter = GeminiAdapter(config=cfg, client=client)
    service = InterpretationService(config=cfg, adapter=adapter)

    result = await service.interpret_text(_make_context(user_text))

    assert result.is_valid is True
    assert isinstance(result.outcome, expected_cls)
    assert result.diagnostics.provider == "gemini"
    assert result.diagnostics.model == "gemini-3.8-flash"
    assert result.diagnostics.thoughts_tokens == 15
    assert result.diagnostics.total_tokens == 180
    assert result.diagnostics.attempt_count == 1
    # Verify store=False and no tools passed
    call_kwargs = client.aio.models.generate_content.call_args.kwargs
    assert call_kwargs["config"].store is False
    assert call_kwargs["config"].tools is None


@pytest.mark.parametrize(
    ("resp", "expected_error_code"),
    [
        (_mock_genai_response("", block_reason="SAFETY"), "PROVIDER_SAFETY_BLOCKED"),
        (_mock_genai_response('{"decision": "no_action"}', finish_reason="SAFETY"), "PROVIDER_SAFETY_BLOCKED"),
        (_mock_genai_response('{"decision": "propose"', finish_reason="MAX_TOKENS"), "GENERATION_TRUNCATED"),
        (_mock_genai_response("   "), "EMPTY_OUTPUT"),
        (_mock_genai_response('not json {"decision": "no_action"}'), "MALFORMED_JSON"),
        (_mock_genai_response('{"decision": "invalid_enum"}'), "SCHEMA_VALIDATION_FAILED"),
    ],
)
@pytest.mark.anyio
async def test_refusal_truncation_and_malformed_output_fail_closed(resp, expected_error_code):
    cfg = _make_settings()
    client = _mock_client_with_side_effect([resp])
    adapter = GeminiAdapter(config=cfg, client=client)
    service = InterpretationService(config=cfg, adapter=adapter)

    result = await service.interpret_text(_make_context("Schedule a walk"))

    assert result.is_valid is False
    assert result.outcome is None
    assert result.error_code == expected_error_code


@pytest.mark.anyio
async def test_missing_or_placeholder_key_rejected_without_leaking_secret(caplog):
    for bad_key in ("", "replace_privately_in_backend_only", "your_gemini_api_key_here"):
        assert is_placeholder_secret(bad_key)
        cfg = _make_settings(GEMINI_API_KEY=SecretStr(bad_key))
        adapter = GeminiAdapter(config=cfg)
        with pytest.raises(ProviderAuthenticationError):
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])

    with caplog.at_level(logging.DEBUG):
        cfg = _make_settings()
        exc = genai_errors.APIError(
            401,
            {"error": {"message": f"Invalid key {_TEST_SECRET}"}},
            None,
        )
        client = _mock_client_with_side_effect([exc])
        adapter = GeminiAdapter(config=cfg, client=client)
        with pytest.raises(ProviderAuthenticationError) as err_info:
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])

    assert _TEST_SECRET not in str(err_info.value)
    assert _TEST_SECRET not in caplog.text
    assert client.aio.models.generate_content.call_count == 1  # No retry on 401


@pytest.mark.anyio
async def test_bounded_retry_and_error_classification():
    cfg = _make_settings(GEMINI_MAX_RETRIES=1)

    # 1. Transient 429 retries once and succeeds
    ok_resp = _mock_genai_response('{"decision": "no_action", "assistant_message": "Hi!", "reason": "Greeting"}')
    err_429 = genai_errors.APIError(429, {"error": {"message": "Rate limited"}}, None)
    client = _mock_client_with_side_effect([err_429, ok_resp])
    adapter = GeminiAdapter(config=cfg, client=client)
    res = await adapter.generate_interpretation([{"role": "user", "content": "hi"}])
    assert res.attempt_count == 2

    # 2. Daily quota 429 does NOT retry
    daily_429 = genai_errors.APIError(
        429,
        {"error": {"details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProject"}]}]}},
        None,
    )
    client_daily = _mock_client_with_side_effect([daily_429])
    adapter_daily = GeminiAdapter(config=cfg, client=client_daily)
    with pytest.raises(ProviderRateLimitError):
        await adapter_daily.generate_interpretation([{"role": "user", "content": "hi"}])
    assert client_daily.aio.models.generate_content.call_count == 1

    # 3. 404 model not found does NOT retry
    err_404 = genai_errors.APIError(404, {"error": {"message": "Not found"}}, None)
    client_404 = _mock_client_with_side_effect([err_404])
    adapter_404 = GeminiAdapter(config=cfg, client=client_404)
    with pytest.raises(ProviderModelNotFoundError):
        await adapter_404.generate_interpretation([{"role": "user", "content": "hi"}])
    assert client_404.aio.models.generate_content.call_count == 1

    # 4. 503 retries once then raises ProviderUnavailableError
    err_503 = genai_errors.APIError(503, {"error": {"message": "Unavailable"}}, None)
    client_503 = _mock_client_with_side_effect([err_503, err_503])
    adapter_503 = GeminiAdapter(config=cfg, client=client_503)
    with pytest.raises(ProviderUnavailableError):
        await adapter_503.generate_interpretation([{"role": "user", "content": "hi"}])
    assert client_503.aio.models.generate_content.call_count == 2

    # 5. Timeout maps to ProviderTimeoutError
    client_to = _mock_client_with_side_effect([TimeoutError("timed out")])
    adapter_to = GeminiAdapter(config=cfg, client=client_to)
    with pytest.raises(ProviderTimeoutError):
        await adapter_to.generate_interpretation([{"role": "user", "content": "hi"}])


@pytest.mark.anyio
async def test_admission_guardrails_and_kill_switch():
    # Kill-switch disables inference immediately
    disabled_cfg = _make_settings(AI_INTERPRETATION_ENABLED=False)
    adapter = GeminiAdapter(config=disabled_cfg)
    with pytest.raises(ProviderDisabledError):
        await adapter.generate_interpretation([{"role": "user", "content": "hi"}])

    # Per-user rate limit & duplicate inflight guard
    tight_cfg = _make_settings(AI_USER_REQUESTS_PER_MINUTE=1, AI_DAILY_TOKEN_BUDGET=100)
    guard = AIAdmissionGuard(config=tight_cfg)

    guard.check_and_reserve(user_key="u1", household_key="h1", inflight_key="turn-1")
    with pytest.raises(ProviderBusyError):
        guard.check_and_reserve(user_key="u2", household_key="h1", inflight_key="turn-1")
    guard.release_inflight("turn-1")

    with pytest.raises(ProviderBudgetExceededError):
        guard.check_and_reserve(user_key="u1", household_key="h1", inflight_key="turn-2")

    guard.record_token_usage(150)
    with pytest.raises(ProviderBudgetExceededError):
        guard.check_and_reserve(user_key="u3", household_key="h2", inflight_key="turn-3")


def test_health_and_readiness_do_not_leak_secrets_or_bypass_auth():
    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    hh_id = uuid.uuid4()
    readiness = client.get(f"/api/v1/households/{hh_id}/assistant/readiness")
    assert readiness.status_code == 401
