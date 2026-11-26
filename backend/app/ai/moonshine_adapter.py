"""
Moonshine Medium Streaming local speech-to-text adapter (Phase 8A.3).
Communicates with the private loopback Moonshine service over HTTP.
"""

from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.ai.exceptions import (
    AudioCorruptError,
    AudioPayloadTooLargeError,
    SpeechProviderBusyError,
    SpeechProviderResponseError,
    SpeechProviderTimeoutError,
    SpeechProviderUnavailableError,
)
from app.ai.schemas import (
    AudioSegmentDiagnostic,
    TranscriptionOutcomeEnum,
    TranscriptResult,
)
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)

_ALLOWED_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def validate_moonshine_base_url(base_url: str) -> str:
    parsed = urlparse(base_url.strip())
    if parsed.scheme not in ("http", "https") or parsed.hostname not in _ALLOWED_LOOPBACK_HOSTS:
        raise SpeechProviderUnavailableError(
            "Moonshine service URL must target a loopback address."
        )
    return base_url.rstrip("/")


class MoonshineAdapter:
    def __init__(
        self,
        config: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.config = config or settings
        self._http_client = http_client

    async def transcribe_file(
        self,
        audio_wav_path: Path,
        duration_seconds: float,
        request_id: str,
        language: str = "en",
    ) -> TranscriptResult:
        if not self.config.MOONSHINE_ENABLED:
            raise SpeechProviderUnavailableError("Local speech transcription is disabled.")

        base_url = validate_moonshine_base_url(self.config.MOONSHINE_BASE_URL)
        url = f"{base_url}/transcribe"

        headers = {"X-Request-Id": request_id}
        if self.config.MOONSHINE_SERVICE_TOKEN:
            headers["Authorization"] = f"Bearer {self.config.MOONSHINE_SERVICE_TOKEN}"

        timeout = httpx.Timeout(
            connect=self.config.MOONSHINE_CONNECT_TIMEOUT_SECONDS,
            read=self.config.MOONSHINE_INFERENCE_TIMEOUT_SECONDS,
            write=self.config.MOONSHINE_CONNECT_TIMEOUT_SECONDS,
            pool=self.config.MOONSHINE_CONNECT_TIMEOUT_SECONDS,
        )

        wav_bytes = audio_wav_path.read_bytes()
        files = {"file": ("normalized_16k.wav", wav_bytes, "audio/wav")}

        try:
            if self._http_client is not None:
                response = await self._http_client.post(
                    url, files=files, headers=headers, timeout=timeout
                )
            else:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(url, files=files, headers=headers)
        except httpx.TimeoutException as exc:
            logger.warning("Moonshine request timed out (request_id=%s): %s", request_id, exc)
            raise SpeechProviderTimeoutError() from exc
        except httpx.HTTPError as exc:
            logger.warning("Moonshine service unreachable (request_id=%s): %s", request_id, exc)
            raise SpeechProviderUnavailableError(
                "Local Moonshine speech service is unavailable. Please check that bw-stt is running."
            ) from exc

        if response.status_code == 200:
            return self._parse_success_response(response, duration_seconds, request_id, language)

        detail = self._extract_error_detail(response)
        code = detail.get("code", "")
        message = detail.get("message", "")

        if response.status_code == 413:
            raise AudioPayloadTooLargeError(message or "Audio upload exceeds maximum permitted file size.")
        if response.status_code == 422:
            raise AudioCorruptError(message or "Audio file is corrupt or cannot be decoded.")
        if response.status_code == 503:
            if code == "SPEECH_PROVIDER_BUSY":
                raise SpeechProviderBusyError(message or "Speech transcription service is currently busy.")
            raise SpeechProviderUnavailableError(
                message or "Local Moonshine speech service is unavailable."
            )
        if response.status_code == 504:
            raise SpeechProviderTimeoutError(message or "Speech transcription request timed out.")

        raise SpeechProviderResponseError(
            message or f"Speech transcription provider returned HTTP {response.status_code}.",
            code=code or "SPEECH_PROVIDER_ERROR",
        )

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> dict:
        try:
            payload = response.json()
            if isinstance(payload, dict) and isinstance(payload.get("detail"), dict):
                return payload["detail"]
        except Exception:
            pass
        return {}

    @staticmethod
    def _parse_success_response(
        response: httpx.Response,
        duration_seconds: float,
        request_id: str,
        language: str,
    ) -> TranscriptResult:
        try:
            data = response.json()
        except Exception as exc:
            raise SpeechProviderResponseError("Invalid JSON from Moonshine service.") from exc

        text = (data.get("text") or "").strip()
        raw_outcome = data.get("outcome")
        if raw_outcome == TranscriptionOutcomeEnum.NO_SPEECH.value or not text:
            outcome = TranscriptionOutcomeEnum.NO_SPEECH
            text = ""
        else:
            outcome = TranscriptionOutcomeEnum.SUCCESS

        raw_segments = data.get("segments")
        segments: list[AudioSegmentDiagnostic] | None = None
        if isinstance(raw_segments, list) and raw_segments:
            segments = [
                AudioSegmentDiagnostic(
                    start_second=seg.get("start_seconds"),
                    end_second=seg.get("end_seconds"),
                    text=seg.get("text"),
                )
                for seg in raw_segments
                if isinstance(seg, dict)
            ]

        return TranscriptResult(
            request_id=data.get("request_id") or request_id,
            text=text,
            outcome=outcome,
            language=data.get("language") or language,
            audio_duration_seconds=float(data.get("audio_duration_seconds") or duration_seconds),
            segments=segments,
        )
