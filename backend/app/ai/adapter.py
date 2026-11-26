"""
LM Studio HTTP adapter for structured AI interpretation.

Adheres strictly to Phase 2B.2 specifications:
- Async HTTP client with strict connection and read timeouts.
- Explicit prohibition on following external redirects (to prevent credential leakage).
- Strict model pinning (no user-supplied overrides).
- JSON Schema structured outputs.
- Normalized error handling without leaking tokens or raw internal errors.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx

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
from app.ai.prompt import LMSTUDIO_RESPONSE_SCHEMA
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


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
    ):
        self.raw_content = raw_content
        self.parsed_json = parsed_json
        self.finish_reason = finish_reason
        self.duration_ms = duration_ms
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens
        self.total_tokens = total_tokens


class LMStudioAdapter:
    """
    HTTP Adapter communicating with LM Studio's OpenAI-compatible /v1/chat/completions endpoint.
    """

    def __init__(
        self,
        config: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.config = config or settings
        self._custom_client = http_client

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
        if not self.config.LMSTUDIO_ENABLED:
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
        )
