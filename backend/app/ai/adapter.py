"""
AI Interpretation Provider Adapters (Gemini Developer API + LM Studio Rollback).

Adheres strictly to security and contract boundaries:
- Fixed trusted HTTPS endpoint for Gemini (no user-supplied base URLs or models).
- Explicit backend API key injection with placeholder rejection and zero secret logging.
- Strict JSON Schema structured outputs with server-side Pydantic validation.
- Bounded timeouts, concurrency, and at most one transient retry within the turn deadline.
- Normalized error handling without leaking tokens, prompts, or raw internal errors.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
import random
import time
from typing import Any, Protocol

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.ai.exceptions import (
    AIInterpretationError,
    ProviderAuthenticationError,
    ProviderDisabledError,
    ProviderModelNotFoundError,
    ProviderOutputParseError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.guardrails import is_placeholder_secret
from app.ai.prompt import LMSTUDIO_RESPONSE_SCHEMA
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)

_THINKING_LEVEL_MAP: dict[str, genai_types.ThinkingLevel] = {
    "low": genai_types.ThinkingLevel.LOW,
    "medium": genai_types.ThinkingLevel.MEDIUM,
    "high": genai_types.ThinkingLevel.HIGH,
}

_SAFETY_BLOCK_FINISH_REASONS = {
    "SAFETY",
    "RECITATION",
    "BLOCKLIST",
    "PROHIBITED_CONTENT",
    "SPII",
    "MODEL_ARMOR",
}


class ProviderGenerationResult:
    """Raw parsed result from provider adapter before domain schema validation."""

    def __init__(
        self,
        raw_content: str,
        parsed_json: dict[str, Any],
        finish_reason: str | None,
        duration_ms: float,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
        thoughts_tokens: int | None = None,
        attempt_count: int = 1,
        provider: str = "lmstudio",
    ):
        self.raw_content = raw_content
        self.parsed_json = parsed_json
        self.finish_reason = finish_reason
        self.duration_ms = duration_ms
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.total_tokens = total_tokens
        self.thoughts_tokens = thoughts_tokens
        self.attempt_count = attempt_count
        self.provider = provider


class InterpretationAdapter(Protocol):
    """Protocol implemented by interpretation provider adapters."""

    async def generate_interpretation(
        self,
        messages: list[dict[str, str]],
        *,
        candidate_ids: list[str] | None = None,
    ) -> ProviderGenerationResult: ...

    async def aclose(self) -> None: ...


def translate_schema_for_gemini(
    base_schema: dict[str, Any],
    *,
    candidate_ids: list[str] | None = None,
) -> dict[str, Any]:
    """
    Translates the authoritative interpretation JSON Schema into a Gemini
    `response_json_schema`-compatible schema without dropping business constraints.
    - Converts type arrays (e.g. ["string", "null"]) into `anyOf` branches.
    - Separates `None` out of `enum` into a `{"type": "null"}` branch.
    - Strips unsupported string length keywords (`minLength`, `maxLength`),
      which remain strictly enforced server-side by Pydantic.
    """
    schema = copy.deepcopy(base_schema)
    if candidate_ids:
        schema["properties"]["operations"]["items"]["properties"]["target_activity_id"] = {
            "type": ["string", "null"],
            "enum": list(candidate_ids) + [None],
        }

    def _transform(node: Any) -> Any:
        if not isinstance(node, dict):
            return node

        out: dict[str, Any] = {}
        for k, v in node.items():
            if k in ("minLength", "maxLength"):
                continue
            if k == "properties" and isinstance(v, dict):
                out[k] = {pk: _transform(pv) for pk, pv in v.items()}
            elif k == "items":
                out[k] = _transform(v)
            elif k in ("anyOf", "oneOf") and isinstance(v, list):
                out[k] = [_transform(item) for item in v]
            else:
                out[k] = v

        node_type = out.get("type")
        if isinstance(node_type, list):
            has_null = "null" in node_type
            non_null_types = [t for t in node_type if t != "null"]
            enum_vals = out.pop("enum", None)

            if len(non_null_types) == 1:
                primary: dict[str, Any] = {
                    k: v for k, v in out.items() if k != "type"
                }
                primary["type"] = non_null_types[0]
                if enum_vals is not None:
                    non_null_enum = [e for e in enum_vals if e is not None]
                    if non_null_enum:
                        primary["enum"] = non_null_enum
                if has_null:
                    return {"anyOf": [primary, {"type": "null"}]}
                return primary

        return out

    return _transform(schema)


def _strip_markdown_fences(content: str) -> str:
    clean = content.strip()
    if clean.startswith("```"):
        lines = clean.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        clean = "\n".join(lines).strip()
    return clean


def _extract_retry_after_seconds(exc: genai_errors.APIError) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if not headers:
        return None
    raw = headers.get("retry-after") or headers.get("Retry-After")
    if not raw:
        return None
    try:
        val = float(raw)
        if val > 0:
            return min(val, 5.0)
    except (TypeError, ValueError):
        return None
    return None


def _is_daily_or_project_quota_exhausted(exc: genai_errors.APIError) -> bool:
    resp_json = getattr(exc, "details", None) or getattr(exc, "response_json", None)
    if not isinstance(resp_json, dict):
        return False
    err = resp_json.get("error")
    if not isinstance(err, dict):
        return False
    details = err.get("details")
    if isinstance(details, list):
        for item in details:
            if not isinstance(item, dict):
                continue
            for v in item.get("violations", []) or []:
                if isinstance(v, dict):
                    qid = str(v.get("quotaId", "")).lower()
                    if "perday" in qid or "daily" in qid:
                        return True
    return False


class GeminiAdapter:
    """
    Stateless Gemini Developer API adapter using the official `google-genai` SDK.
    """

    def __init__(
        self,
        config: Settings | None = None,
        client: genai.Client | None = None,
    ) -> None:
        self.config = config or settings
        self._injected_client = client
        self._client: genai.Client | None = client

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client

        api_key = self.config.GEMINI_API_KEY.get_secret_value().strip()
        if is_placeholder_secret(api_key):
            raise ProviderAuthenticationError(
                "Gemini API key is not configured. Populate GEMINI_API_KEY in backend/.env."
            )

        timeout_ms = max(1000, int(self.config.GEMINI_REQUEST_TIMEOUT_SECONDS * 1000))
        http_options = genai_types.HttpOptions(
            base_url=self.config.GEMINI_BASE_URL,
            timeout=timeout_ms,
            retry_options=genai_types.HttpRetryOptions(attempts=1),
        )
        self._client = genai.Client(
            api_key=api_key,
            vertexai=False,
            http_options=http_options,
        )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and self._injected_client is None:
            try:
                await self._client.aio.aclose()
            except (OSError, RuntimeError) as exc:
                logger.debug("Ignoring Gemini client close error: %s", type(exc).__name__)
            finally:
                self._client = None

    async def generate_interpretation(
        self,
        messages: list[dict[str, str]],
        *,
        candidate_ids: list[str] | None = None,
    ) -> ProviderGenerationResult:
        if not self.config.AI_INTERPRETATION_ENABLED or not self.config.GEMINI_ENABLED:
            raise ProviderDisabledError("AI interpretation is disabled in configuration.")

        api_key = self.config.GEMINI_API_KEY.get_secret_value().strip()
        if is_placeholder_secret(api_key):
            raise ProviderAuthenticationError(
                "Gemini API key is not configured. Populate GEMINI_API_KEY in backend/.env."
            )

        system_parts = [
            m["content"] for m in messages if m.get("role") == "system" and m.get("content")
        ]
        user_parts = [
            m["content"] for m in messages if m.get("role") != "system" and m.get("content")
        ]
        system_instruction = "\n\n".join(system_parts) if system_parts else None
        user_content = "\n\n".join(user_parts)

        gemini_schema = translate_schema_for_gemini(
            LMSTUDIO_RESPONSE_SCHEMA["schema"],
            candidate_ids=candidate_ids,
        )
        thinking_level = _THINKING_LEVEL_MAP[self.config.GEMINI_THINKING_LEVEL]
        gen_config = genai_types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_json_schema=gemini_schema,
            max_output_tokens=self.config.GEMINI_MAX_OUTPUT_TOKENS,
            thinking_config=genai_types.ThinkingConfig(
                thinking_level=thinking_level,
                include_thoughts=False,
            ),
            store=False,
        )

        client = self._get_client()
        start_time = time.perf_counter()
        total_budget = self.config.GEMINI_TOTAL_TIMEOUT_SECONDS
        deadline = start_time + total_budget
        max_attempts = 1 + self.config.GEMINI_MAX_RETRIES

        async def _run_bounded() -> tuple[Any, int]:
            attempt = 0
            while attempt < max_attempts:
                attempt += 1
                remaining = deadline - time.perf_counter()
                if remaining <= 0.1:
                    raise ProviderTimeoutError("Gemini request exceeded overall time budget.")
                per_attempt_timeout = min(self.config.GEMINI_REQUEST_TIMEOUT_SECONDS, remaining)
                try:
                    response = await asyncio.wait_for(
                        client.aio.models.generate_content(
                            model=self.config.GEMINI_MODEL,
                            contents=user_content,
                            config=gen_config,
                        ),
                        timeout=per_attempt_timeout,
                    )
                    return response, attempt
                except genai_errors.APIError as exc:
                    status_code = getattr(exc, "code", None)
                    logger.warning(
                        "Gemini APIError status=%s attempt=%d/%d",
                        status_code,
                        attempt,
                        max_attempts,
                    )
                    if status_code in (401, 403):
                        raise ProviderAuthenticationError(
                            "Gemini authentication failed: invalid or unauthorized API key."
                        ) from exc
                    if status_code == 404:
                        raise ProviderModelNotFoundError(
                            f"Configured model '{self.config.GEMINI_MODEL}' was not found or is unavailable."
                        ) from exc
                    if status_code == 400:
                        raise ProviderResponseError(
                            "Gemini rejected the interpretation request or schema.",
                            code="HTTP_400",
                        ) from exc
                    if status_code == 429:
                        if (
                            attempt < max_attempts
                            and not _is_daily_or_project_quota_exhausted(exc)
                        ):
                            retry_after = _extract_retry_after_seconds(exc)
                            delay = retry_after if retry_after is not None else random.uniform(0.4, 1.0)
                            if (deadline - time.perf_counter()) > (delay + 1.5):
                                await asyncio.sleep(delay)
                                continue
                        raise ProviderRateLimitError(
                            "Gemini rate limit or quota exceeded. Please try again shortly."
                        ) from exc
                    if status_code in (500, 502, 503, 504):
                        if attempt < max_attempts:
                            delay = random.uniform(0.4, 1.0)
                            if (deadline - time.perf_counter()) > (delay + 1.5):
                                await asyncio.sleep(delay)
                                continue
                        raise ProviderUnavailableError(
                            "Gemini service is temporarily unavailable."
                        ) from exc
                    raise ProviderResponseError(
                        f"Gemini returned HTTP error {status_code or 'unknown'}.",
                        code=f"HTTP_{status_code}" if status_code else "PROVIDER_ERROR",
                    ) from exc
                except (TimeoutError, httpx.TimeoutException) as exc:
                    logger.warning("Gemini request timed out on attempt=%d/%d", attempt, max_attempts)
                    raise ProviderTimeoutError(
                        "Gemini response generation exceeded timeout budget."
                    ) from exc
                except (OSError, httpx.ConnectError) as exc:
                    logger.warning(
                        "Gemini transport failure type=%s attempt=%d/%d",
                        type(exc).__name__,
                        attempt,
                        max_attempts,
                    )
                    if attempt < max_attempts:
                        delay = random.uniform(0.3, 0.8)
                        if (deadline - time.perf_counter()) > (delay + 1.5):
                            await asyncio.sleep(delay)
                            continue
                    raise ProviderUnavailableError(
                        "Could not reach Gemini API service."
                    ) from exc
                except AIInterpretationError:
                    raise
                except Exception as exc:
                    logger.error(
                        "Unexpected error in Gemini communication: %s",
                        type(exc).__name__,
                    )
                    raise ProviderUnavailableError(
                        "Unexpected error communicating with Gemini API."
                    ) from exc

            raise ProviderUnavailableError("Gemini request failed after bounded retries.")

        try:
            response, attempt_count = await asyncio.wait_for(
                _run_bounded(),
                timeout=total_budget + 0.5,
            )
        except TimeoutError as exc:
            raise ProviderTimeoutError("Gemini request exceeded overall time budget.") from exc

        duration_ms = (time.perf_counter() - start_time) * 1000.0
        return self._process_gemini_response(response, duration_ms, attempt_count)

    def _process_gemini_response(
        self,
        response: Any,
        duration_ms: float,
        attempt_count: int,
    ) -> ProviderGenerationResult:
        prompt_feedback = getattr(response, "prompt_feedback", None)
        block_reason = getattr(prompt_feedback, "block_reason", None)
        if block_reason is not None and str(block_reason) not in ("", "BLOCK_REASON_UNSPECIFIED"):
            raise ProviderResponseError(
                "Request was blocked by provider safety policy.",
                code="PROVIDER_SAFETY_BLOCKED",
            )

        candidates = getattr(response, "candidates", None)
        if not candidates or not isinstance(candidates, list):
            raise ProviderOutputParseError(
                "Provider response returned no candidates.",
                code="EMPTY_CANDIDATES",
            )

        candidate = candidates[0]
        raw_finish = getattr(candidate, "finish_reason", None)
        finish_reason = (
            raw_finish.name if hasattr(raw_finish, "name") else str(raw_finish) if raw_finish else None
        )

        if finish_reason == "MAX_TOKENS":
            raise ProviderOutputParseError(
                "Model generation was truncated due to output token limit.",
                code="GENERATION_TRUNCATED",
            )
        if finish_reason in _SAFETY_BLOCK_FINISH_REASONS:
            raise ProviderResponseError(
                "Model output was blocked by provider safety policy.",
                code="PROVIDER_SAFETY_BLOCKED",
            )
        if finish_reason and finish_reason not in ("STOP", "FINISH_REASON_UNSPECIFIED"):
            raise ProviderOutputParseError(
                f"Model stopped with unexpected finish reason: {finish_reason}.",
                code="UNEXPECTED_FINISH_REASON",
            )

        content_text = ""
        cand_content = getattr(candidate, "content", None)
        parts = getattr(cand_content, "parts", None) if cand_content else None
        if parts and isinstance(parts, list):
            text_chunks = [
                part.text
                for part in parts
                if not getattr(part, "thought", False) and isinstance(getattr(part, "text", None), str)
            ]
            content_text = "".join(text_chunks)
        elif isinstance(getattr(response, "text", None), str):
            content_text = response.text

        if not content_text or not content_text.strip():
            raise ProviderOutputParseError(
                "Generated content is missing or empty.",
                code="EMPTY_OUTPUT",
            )

        clean_content = _strip_markdown_fences(content_text)
        try:
            parsed_json = json.loads(clean_content)
        except Exception as exc:
            raise ProviderOutputParseError(
                "Generated content could not be parsed as valid JSON.",
                code="MALFORMED_JSON",
            ) from exc

        if not isinstance(parsed_json, dict):
            raise ProviderOutputParseError(
                "Generated JSON root must be an object.",
                code="MALFORMED_JSON",
            )

        usage = getattr(response, "usage_metadata", None)
        prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
        completion_tokens = getattr(usage, "candidates_token_count", None) if usage else None
        thoughts_tokens = getattr(usage, "thoughts_token_count", None) if usage else None
        total_tokens = getattr(usage, "total_token_count", None) if usage else None

        return ProviderGenerationResult(
            raw_content=content_text,
            parsed_json=parsed_json,
            finish_reason=finish_reason,
            duration_ms=duration_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            thoughts_tokens=thoughts_tokens,
            attempt_count=attempt_count,
            provider="gemini",
        )


class LMStudioAdapter:
    """
    HTTP Adapter communicating with LM Studio's OpenAI-compatible /v1/chat/completions endpoint.
    Retained strictly as an explicit rollback option (LLM_PROVIDER=lmstudio).
    """

    def __init__(
        self,
        config: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.config = config or settings
        self._custom_client = http_client

    async def aclose(self) -> None:
        return None

    async def generate_interpretation(
        self,
        messages: list[dict[str, str]],
        *,
        client: httpx.AsyncClient | None = None,
        candidate_ids: list[str] | None = None,
    ) -> ProviderGenerationResult:
        """
        Executes a bounded, authenticated structured chat completion against LM Studio.
        """
        if not self.config.AI_INTERPRETATION_ENABLED or not self.config.LMSTUDIO_ENABLED:
            raise ProviderDisabledError("LM Studio integration is disabled in configuration.")

        api_key = self.config.LMSTUDIO_API_KEY.get_secret_value()
        if not api_key:
            raise ProviderAuthenticationError(
                "LM Studio API token is not configured. Populate LMSTUDIO_API_KEY in backend/.env."
            )

        endpoint = f"{self.config.LMSTUDIO_BASE_URL.rstrip('/')}/chat/completions"

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        import copy

        response_schema = copy.deepcopy(LMSTUDIO_RESPONSE_SCHEMA)
        if candidate_ids:
            cand_enum: list[str | None] = list(candidate_ids) + [None]
            response_schema["schema"]["properties"]["operations"]["items"]["properties"]["target_activity_id"]["enum"] = cand_enum

        payload: dict[str, Any] = {
            "model": self.config.LMSTUDIO_MODEL,
            "messages": messages,
            "temperature": 0.0,
            "max_tokens": self.config.LMSTUDIO_MAX_OUTPUT_TOKENS,
            "response_format": {
                "type": "json_schema",
                "json_schema": response_schema,
            },
        }

        timeouts = httpx.Timeout(
            connect=self.config.LMSTUDIO_CONNECT_TIMEOUT_SECONDS,
            read=self.config.LMSTUDIO_READ_TIMEOUT_SECONDS,
            write=self.config.LMSTUDIO_CONNECT_TIMEOUT_SECONDS,
            pool=self.config.LMSTUDIO_TOTAL_TIMEOUT_SECONDS,
        )

        start_time = time.perf_counter()

        # Decide client management: custom client, passed client, or short-lived bounded client
        active_client = client or self._custom_client

        try:
            if active_client is not None:
                response = await self._send_request(active_client, endpoint, headers, payload, timeouts)
            else:
                async with httpx.AsyncClient(
                    timeout=timeouts,
                    follow_redirects=False,  # Security: Never forward credentials across redirects
                ) as managed_client:
                    response = await self._send_request(managed_client, endpoint, headers, payload, timeouts)
        except httpx.ConnectError as exc:
            logger.warning("LM Studio connection refused or host unavailable: %s", type(exc).__name__)
            raise ProviderUnavailableError("Could not connect to LM Studio service at base URL.") from exc
        except httpx.ConnectTimeout as exc:
            logger.warning("LM Studio connection timed out.")
            raise ProviderTimeoutError("Connection to LM Studio timed out.") from exc
        except httpx.ReadTimeout as exc:
            logger.warning("LM Studio read timed out.")
            raise ProviderTimeoutError("LM Studio response generation exceeded read timeout.") from exc
        except httpx.TimeoutException as exc:
            logger.warning("LM Studio request timed out.")
            raise ProviderTimeoutError("LM Studio request exceeded overall time budget.") from exc
        except (ProviderDisabledError, ProviderAuthenticationError, ProviderModelNotFoundError,
                ProviderRateLimitError, ProviderResponseError, ProviderOutputParseError):
            raise
        except Exception as exc:
            logger.error("Unexpected error in LM Studio communication: %s", type(exc).__name__)
            raise ProviderUnavailableError("Unexpected network failure contacting LM Studio.") from exc

        duration_ms = (time.perf_counter() - start_time) * 1000.0

        return self._process_response(response, duration_ms)

    async def _send_request(
        self,
        client: httpx.AsyncClient,
        endpoint: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeouts: httpx.Timeout,
    ) -> httpx.Response:
        try:
            response = await client.post(
                endpoint,
                headers=headers,
                json=payload,
                timeout=timeouts,
                follow_redirects=False,
            )
            return response
        except httpx.HTTPStatusError as exc:
            return exc.response

    def _process_response(self, response: httpx.Response, duration_ms: float) -> ProviderGenerationResult:
        if response.status_code == 401 or response.status_code == 403:
            raise ProviderAuthenticationError("LM Studio authentication failed: invalid or unauthorized token.")
        if response.status_code == 404:
            raise ProviderModelNotFoundError(
                f"Configured model '{self.config.LMSTUDIO_MODEL}' not found or endpoint invalid."
            )
        if response.status_code == 429:
            raise ProviderRateLimitError("LM Studio is busy or rate limited.")
        if response.status_code >= 400:
            raise ProviderResponseError(
                f"LM Studio returned HTTP error {response.status_code}.",
                code=f"HTTP_{response.status_code}",
            )

        try:
            body = response.json()
        except Exception as exc:
            raise ProviderOutputParseError("Provider returned malformed non-JSON HTTP response body.") from exc

        choices = body.get("choices")
        if not choices or not isinstance(choices, list):
            raise ProviderOutputParseError("Provider response missing 'choices' array.")

        choice = choices[0]
        finish_reason = choice.get("finish_reason")
        if finish_reason == "length":
            raise ProviderOutputParseError(
                "Model generation was truncated due to output token limit.",
                code="GENERATION_TRUNCATED",
            )

        message = choice.get("message")
        if not message or not isinstance(message, dict):
            raise ProviderOutputParseError("Choice missing 'message' object.")

        content = message.get("content")
        if not content or not isinstance(content, str):
            raise ProviderOutputParseError("Generated content is missing or empty.")

        # Clean any accidental code block wrapper if model output included them despite instructions
        clean_content = content.strip()
        if clean_content.startswith("```"):
            lines = clean_content.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            clean_content = "\n".join(lines).strip()

        try:
            parsed_json = json.loads(clean_content)
        except Exception as exc:
            raise ProviderOutputParseError(
                "Generated content could not be parsed as valid JSON.",
                code="MALFORMED_JSON",
            ) from exc

        usage = body.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens")
        completion_tokens = usage.get("completion_tokens")
        total_tokens = usage.get("total_tokens")

        return ProviderGenerationResult(
            raw_content=content,
            parsed_json=parsed_json,
            finish_reason=finish_reason,
            duration_ms=duration_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            provider="lmstudio",
        )


def create_interpretation_adapter(
    config: Settings | None = None,
) -> InterpretationAdapter:
    """
    Factory returning the configured interpretation provider adapter.
    Never silently falls back or races multiple providers.
    """
    cfg = config or settings
    if cfg.LLM_PROVIDER == "gemini":
        return GeminiAdapter(config=cfg)
    if cfg.LLM_PROVIDER == "lmstudio":
        return LMStudioAdapter(config=cfg)
    raise ValueError(f"Unsupported LLM_PROVIDER: {cfg.LLM_PROVIDER}")
