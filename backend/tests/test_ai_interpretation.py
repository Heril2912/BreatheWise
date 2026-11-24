"""
Comprehensive deterministic unit and integration test suite for AI Interpretation (Phase 2B.2).
"""

import json
import uuid
from datetime import date, datetime, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from pydantic import SecretStr

from app.ai.adapter import LMStudioAdapter
from app.ai.exceptions import (
    ProviderAuthenticationError,
    ProviderDisabledError,
    ProviderModelNotFoundError,
    ProviderOutputParseError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.prompt import INTERPRETATION_PROMPT_VERSION, build_interpretation_prompt
from app.ai.schemas import (
    INTERPRETATION_SCHEMA_VERSION,
    CandidateActivitySummary,
    InterpretationContextEnvelope,
    RawClarifyDecision,
    RawNoActionDecision,
    RawProposeDecision,
    RawProposedCreateActivity,
    RawProposedQueryActivities,
    RawProposedUpdateActivity,
    RawQueryDecision,
)
from app.ai.service import InterpretationService
from app.core.config import Settings
from app.modules.planner.schemas import ActivityStatusEnum, SubjectTypeEnum


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        LMSTUDIO_ENABLED=True,
        LMSTUDIO_BASE_URL="http://127.0.0.1:1234/v1",
        LMSTUDIO_MODEL="qwen/qwen3-4b-2507",
        LMSTUDIO_API_KEY=SecretStr("mock-test-token-12345"),
        LMSTUDIO_CONNECT_TIMEOUT_SECONDS=1.0,
        LMSTUDIO_READ_TIMEOUT_SECONDS=2.0,
        LMSTUDIO_TOTAL_TIMEOUT_SECONDS=3.0,
        LMSTUDIO_MAX_INPUT_CHARS=500,
        LMSTUDIO_MAX_OUTPUT_TOKENS=512,
        LMSTUDIO_MAX_CANDIDATES=5,
    )


@pytest.fixture
def sample_context() -> InterpretationContextEnvelope:
    return InterpretationContextEnvelope(
        user_text="Add a walk tomorrow at seven in the morning.",
        timezone="Asia/Kolkata",
        request_timestamp=datetime(2026, 11, 24, 14, 30, 0, tzinfo=timezone.utc),
        candidates=[],
    )


# -----------------------------------------------------------------------------
# 1. Adapter Unit Tests with Mock Transport
# -----------------------------------------------------------------------------


@pytest.mark.anyio
async def test_adapter_correct_request_and_auth_header(test_settings: Settings):
    captured_request: httpx.Request | None = None

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_request
        captured_request = request
        resp_data = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": json.dumps({
                            "decision": "propose",
                            "operations": [
                                {
                                    "operation": "create_activity",
                                    "title": "Walk",
                                    "evidence": [{"quote": "walk"}],
                                }
                            ],
                        })
                    },
                }
            ],
            "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        }
        return httpx.Response(200, json=resp_data)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        messages = [{"role": "user", "content": "hello"}]
        result = await adapter.generate_interpretation(messages)

        assert captured_request is not None
        assert captured_request.url == "http://127.0.0.1:1234/v1/chat/completions"
        assert captured_request.headers["Authorization"] == "Bearer mock-test-token-12345"
        payload = json.loads(captured_request.content)
        assert payload["model"] == "qwen/qwen3-4b-2507"
        assert payload["response_format"]["type"] == "json_schema"
        assert result.finish_reason == "stop"
        assert result.prompt_tokens == 100
        assert result.total_tokens == 150


@pytest.mark.anyio
async def test_adapter_missing_token_raises_auth_error(test_settings: Settings):
    test_settings.LMSTUDIO_API_KEY = SecretStr("")
    adapter = LMStudioAdapter(config=test_settings)
    with pytest.raises(ProviderAuthenticationError) as exc_info:
        await adapter.generate_interpretation([{"role": "user", "content": "hi"}])
    assert "Populate LMSTUDIO_API_KEY" in str(exc_info.value)


@pytest.mark.anyio
async def test_adapter_disabled_raises_provider_disabled(test_settings: Settings):
    test_settings.LMSTUDIO_ENABLED = False
    adapter = LMStudioAdapter(config=test_settings)
    with pytest.raises(ProviderDisabledError):
        await adapter.generate_interpretation([{"role": "user", "content": "hi"}])


@pytest.mark.anyio
async def test_adapter_connection_refused_error(test_settings: Settings):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        with pytest.raises(ProviderUnavailableError):
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])


@pytest.mark.anyio
async def test_adapter_timeout_handling(test_settings: Settings):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Read timed out")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        with pytest.raises(ProviderTimeoutError):
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])


@pytest.mark.anyio
async def test_adapter_http_error_statuses(test_settings: Settings):
    # Test 401
    transport_401 = httpx.MockTransport(lambda req: httpx.Response(401, text="Unauthorized"))
    async with httpx.AsyncClient(transport=transport_401) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        with pytest.raises(ProviderAuthenticationError):
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])

    # Test 404 (Model not found)
    transport_404 = httpx.MockTransport(lambda req: httpx.Response(404, text="Not Found"))
    async with httpx.AsyncClient(transport=transport_404) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        with pytest.raises(ProviderModelNotFoundError):
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])

    # Test 429 (Rate limit)
    transport_429 = httpx.MockTransport(lambda req: httpx.Response(429, text="Too Many Requests"))
    async with httpx.AsyncClient(transport=transport_429) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        with pytest.raises(ProviderRateLimitError):
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])


@pytest.mark.anyio
async def test_adapter_truncated_generation_rejection(test_settings: Settings):
    resp_data = {
        "choices": [
            {
                "finish_reason": "length",  # Truncated!
                "message": {"content": '{"decision": "propose"}'},
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=resp_data))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        with pytest.raises(ProviderOutputParseError) as exc_info:
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])
        assert exc_info.value.code == "GENERATION_TRUNCATED"


@pytest.mark.anyio
async def test_adapter_malformed_json_rejection(test_settings: Settings):
    resp_data = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"content": "This is not JSON at all."},
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=resp_data))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        with pytest.raises(ProviderOutputParseError) as exc_info:
            await adapter.generate_interpretation([{"role": "user", "content": "hi"}])
        assert exc_info.value.code == "MALFORMED_JSON"


# -----------------------------------------------------------------------------
# 2. Service Interpretation Tests (Discriminated Outcomes)
# -----------------------------------------------------------------------------


@pytest.mark.anyio
async def test_service_propose_create_success(test_settings: Settings, sample_context: InterpretationContextEnvelope):
    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "propose",
                        "operations": [
                            {
                                "operation": "create_activity",
                                "title": "Walk",
                                "scheduled_date": "2026-11-25",
                                "raw_time_expression": "tomorrow at seven in the morning",
                                "evidence": [{"quote": "walk"}],
                            }
                        ],
                    })
                },
            }
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 30, "total_tokens": 80},
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(sample_context)
        assert res.is_valid is True
        assert res.outcome is not None
        assert isinstance(res.outcome, RawProposeDecision)
        assert len(res.outcome.operations) == 1
        op = res.outcome.operations[0]
        assert isinstance(op, RawProposedCreateActivity)
        assert op.title == "Walk"
        assert op.scheduled_date == date(2026, 11, 25)
        assert res.diagnostics.validation_status == "VALID"
        assert res.diagnostics.prompt_version == INTERPRETATION_PROMPT_VERSION


@pytest.mark.anyio
async def test_service_propose_update_with_valid_candidate(test_settings: Settings):
    cand_id = uuid.uuid4()
    context = InterpretationContextEnvelope(
        user_text="Change the walk tolodhi gardens and remove the description.",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=[
            CandidateActivitySummary(
                id=cand_id,
                title="Morning Walk",
                status=ActivityStatusEnum.PLANNED,
            )
        ],
    )

    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "propose",
                        "operations": [
                            {
                                "operation": "update_activity",
                                "target_activity_id": str(cand_id),
                                "location": "Lodhi Gardens",
                                "clear_fields": ["description"],
                                "evidence": [{"quote": "walk"}],
                            }
                        ],
                    })
                },
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(context)
        assert res.is_valid is True
        assert isinstance(res.outcome, RawProposeDecision)
        op = res.outcome.operations[0]
        assert isinstance(op, RawProposedUpdateActivity)
        assert op.target_activity_id == cand_id
        assert op.location == "Lodhi Gardens"
        assert "description" in op.clear_fields


@pytest.mark.anyio
async def test_service_rejects_invented_candidate_id(test_settings: Settings):
    cand_id = uuid.uuid4()
    hallucinated_id = uuid.uuid4()
    context = InterpretationContextEnvelope(
        user_text="Reschedule it for 8pm",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=[
            CandidateActivitySummary(
                id=cand_id,
                title="Existing Walk",
                status=ActivityStatusEnum.PLANNED,
            )
        ],
    )

    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "propose",
                        "operations": [
                            {
                                "operation": "update_activity",
                                "target_activity_id": str(hallucinated_id),
                                "evidence": [{"quote": "Reschedule"}],
                            }
                        ],
                    })
                },
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(context)
        assert res.is_valid is False
        assert res.error_code == "INTEGRITY_CHECK_FAILED"
        assert "not in supplied candidates" in res.error_message


@pytest.mark.anyio
async def test_service_clarify_decision(test_settings: Settings):
    context = InterpretationContextEnvelope(
        user_text="Move it to eight.",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=[],
    )

    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "clarify",
                        "question": "Which activity would you like to move to eight?",
                        "candidate_activity_ids": [],
                    })
                },
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(context)
        assert res.is_valid is True
        assert isinstance(res.outcome, RawClarifyDecision)
        assert "Which activity" in res.outcome.question


@pytest.mark.anyio
async def test_service_query_decision(test_settings: Settings):
    context = InterpretationContextEnvelope(
        user_text="What activities do I have tomorrow?",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=[],
    )

    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "query",
                        "query_operation": {
                            "operation": "query_activities",
                            "target_date": "2026-11-25",
                            "evidence": [{"quote": "What activities do I have tomorrow?"}],
                        },
                    })
                },
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(context)
        assert res.is_valid is True
        assert isinstance(res.outcome, RawQueryDecision)
        assert res.outcome.query_operation.target_date == date(2026, 11, 25)


@pytest.mark.anyio
async def test_service_no_action_for_negation_or_tentative(test_settings: Settings):
    context = InterpretationContextEnvelope(
        user_text="Do not cancel my walk tomorrow.",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=[],
    )

    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "no_action",
                        "reason": "User expressed negation requesting not to cancel their walk.",
                    })
                },
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(context)
        assert res.is_valid is True
        assert isinstance(res.outcome, RawNoActionDecision)
        assert "negation" in res.outcome.reason


@pytest.mark.anyio
async def test_service_input_length_and_candidate_bounds(test_settings: Settings):
    # Exceed character bound
    long_text = "a" * (test_settings.LMSTUDIO_MAX_INPUT_CHARS + 1)
    context = InterpretationContextEnvelope(
        user_text=long_text,
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
    )
    service = InterpretationService(config=test_settings)
    res = await service.interpret_text(context)
    assert res.is_valid is False
    assert res.error_code == "INPUT_TOO_LONG"

    # Exceed candidate bound
    too_many_candidates = [
        CandidateActivitySummary(id=uuid.uuid4(), title=f"Act {i}", status=ActivityStatusEnum.PLANNED)
        for i in range(test_settings.LMSTUDIO_MAX_CANDIDATES + 1)
    ]
    context2 = InterpretationContextEnvelope(
        user_text="Valid short text",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=too_many_candidates,
    )
    res2 = await service.interpret_text(context2)
    assert res2.is_valid is False
    assert res2.error_code == "TOO_MANY_CANDIDATES"


@pytest.mark.anyio
async def test_service_rejects_invented_evidence_quote(test_settings: Settings):
    context = InterpretationContextEnvelope(
        user_text="Schedule a yoga session",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=[],
    )

    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "propose",
                        "operations": [
                            {
                                "operation": "create_activity",
                                "title": "Yoga",
                                "evidence": [{"quote": "go play football now"}],  # quote not in user text!
                            }
                        ],
                    })
                },
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(context)
        assert res.is_valid is False
        assert res.error_code == "INTEGRITY_CHECK_FAILED"
        assert "not found in user input text" in res.error_message


@pytest.mark.anyio
async def test_service_rejects_unsupported_operation_or_clear_fields(test_settings: Settings):
    context = InterpretationContextEnvelope(
        user_text="Delete everything",
        timezone="UTC",
        request_timestamp=datetime.now(timezone.utc),
        candidates=[],
    )

    mock_response = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "content": json.dumps({
                        "decision": "propose",
                        "operations": [
                            {
                                "operation": "delete_all_activities",  # Unsupported!
                                "evidence": [{"quote": "Delete everything"}],
                            }
                        ],
                    })
                },
            }
        ]
    }
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_response))
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = LMStudioAdapter(config=test_settings, http_client=client)
        service = InterpretationService(config=test_settings, adapter=adapter)

        res = await service.interpret_text(context)
        assert res.is_valid is False
        assert res.error_code == "SCHEMA_VALIDATION_FAILED"
