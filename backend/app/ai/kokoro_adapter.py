"""
Kokoro TTS HTTP adapter communicating with local private Kokoro service (Phase 5A.3).

Adheres strictly to Phase 5A.3 specifications:
- Loopback base URL only (http://127.0.0.1:7861 by default). Never accepts provider URL from client requests.
- Validates loopback configuration to prevent accidental remote or internal network exposure.
- Bounded concurrency with queue timeout.
- Communicates with private service's POST /synthesize endpoint.
- Validates returned audio/wav bytes, header structure, duration, and sample rate.
- Distinguishes disabled, unavailable, busy, timeout, and response errors.
- Never logs text, credentials, or audio contents.
"""

from __future__ import annotations

import asyncio
import io
import logging
from urllib.parse import urlparse
import wave

import httpx

from app.ai.exceptions import (
    TTSProviderBusyError,
    TTSProviderDisabledError,
    TTSProviderResponseError,
    TTSProviderTimeoutError,
    TTSProviderUnavailableError,
)
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


def validate_kokoro_base_url(url_str: str) -> str:
    """
    Validates that the Kokoro server URL is strictly configured to a loopback address.
    Rejects remote or arbitrary network targets.
    """
    parsed = urlparse(url_str)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Invalid Kokoro URL scheme: {parsed.scheme}")

    hostname = (parsed.hostname or "").lower()
    if hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(
            f"Security restriction: Kokoro base URL must be loopback (127.0.0.1 / localhost), got '{hostname}'"
        )
    return url_str.rstrip("/")


class KokoroAdapter:
    """
    HTTP client adapter for private Kokoro TTS service /synthesize endpoint.
    Maintains a concurrency semaphore to prevent unbounded backend queuing.
    """

    def __init__(
        self,
        config: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.config = config or settings
        self._custom_client = http_client
        self._semaphore = asyncio.Semaphore(self.config.KOKORO_MAX_CONCURRENT_REQUESTS)

    def _get_client(self) -> httpx.AsyncClient:
        if self._custom_client is not None:
            return self._custom_client
        timeout = httpx.Timeout(
            connect=self.config.KOKORO_CONNECT_TIMEOUT_SECONDS,
            read=self.config.KOKORO_INFERENCE_TIMEOUT_SECONDS,
            write=self.config.KOKORO_INFERENCE_TIMEOUT_SECONDS,
            pool=self.config.KOKORO_TOTAL_TIMEOUT_SECONDS,
        )
        return httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,  # Security: never follow redirects
        )

    async def synthesize_text(
        self,
        text: str,
        voice: str | None = None,
        speed: float = 1.0,
        request_id: str | None = None,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> tuple[bytes, float, int]:
        """
        Synthesizes text into mono 16-bit PCM WAV audio.
        Returns: (wav_bytes, duration_seconds, sample_rate)
        """
        if not self.config.KOKORO_ENABLED:
            raise TTSProviderDisabledError("Text-to-speech synthesis is disabled in configuration.")

        validated_base = validate_kokoro_base_url(self.config.KOKORO_BASE_URL)
        endpoint = f"{validated_base}/synthesize"

        # Concurrency / capacity control
        try:
            await asyncio.wait_for(
                self._semaphore.acquire(),
                timeout=self.config.KOKORO_MAX_QUEUE_WAIT_SECONDS,
            )
        except TimeoutError:
            logger.warning("Kokoro synthesis queue exhausted for request %s", request_id)
            raise TTSProviderBusyError()

        req_voice = (voice or self.config.KOKORO_DEFAULT_VOICE).strip().lower()
        payload = {
            "text": text,
            "voice": req_voice,
            "speed": float(speed),
            "request_id": request_id,
        }

        headers = {
            "Content-Type": "application/json",
            "Accept": "audio/wav",
        }
        if self.config.KOKORO_SERVICE_TOKEN:
            headers["Authorization"] = f"Bearer {self.config.KOKORO_SERVICE_TOKEN}"

        active_client = client or (self._custom_client if self._custom_client is not None else self._get_client())

        try:
            try:
                # Stream/read response with bounded byte enforcement
                response = await active_client.post(
                    endpoint,
                    json=payload,
                    headers=headers,
                )
            except (httpx.ConnectError, httpx.NetworkError) as exc:
                logger.warning("Failed to connect to Kokoro service at %s: %s", endpoint, exc)
                raise TTSProviderUnavailableError(
                    f"Kokoro text-to-speech service is unreachable at {self.config.KOKORO_BASE_URL}."
                ) from exc
            except (TimeoutError, httpx.TimeoutException) as exc:
                logger.warning("Kokoro synthesis request timed out for request %s: %s", request_id, exc)
                raise TTSProviderTimeoutError() from exc
            except Exception as exc:
                logger.warning("Unexpected error communicating with Kokoro service: %s", exc)
                raise TTSProviderUnavailableError(
                    "Unexpected error communicating with local text-to-speech service."
                ) from exc

            # Map status codes
            if response.status_code == 503:
                raise TTSProviderBusyError("Kokoro text-to-speech service is busy or not ready.")
            if response.status_code in (400, 422):
                raise TTSProviderResponseError(
                    f"Kokoro service rejected synthesis parameters: {response.text}",
                    code="INVALID_TTS_PARAMETERS",
                )
            if response.status_code == 401:
                raise TTSProviderResponseError(
                    "Kokoro service rejected service authentication token.",
                    code="TTS_AUTH_ERROR",
                )
            if response.status_code != 200:
                raise TTSProviderResponseError(
                    f"Kokoro service returned unexpected HTTP status {response.status_code}.",
                    code="TTS_PROVIDER_ERROR",
                )

            # Validate Content-Type
            content_type = response.headers.get("content-type", "")
            if "audio/wav" not in content_type and "audio/x-wav" not in content_type:
                raise TTSProviderResponseError(
                    f"Expected audio/wav from Kokoro service, got '{content_type}'.",
                    code="INVALID_AUDIO_FORMAT",
                )

            # Enforce max byte bounds while reading
            wav_bytes = response.content
            if len(wav_bytes) > self.config.KOKORO_MAX_RESPONSE_BYTES:
                raise TTSProviderResponseError(
                    f"Audio response size ({len(wav_bytes)} bytes) exceeded maximum allowed limit.",
                    code="TTS_RESPONSE_TOO_LARGE",
                )
            if len(wav_bytes) < 44:  # Minimum valid WAV header size
                raise TTSProviderResponseError(
                    "Audio response from Kokoro service was empty or corrupt.",
                    code="TTS_AUDIO_CORRUPT",
                )

            # Format verification: inspect WAV header directly
            try:
                with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                    channels = wf.getnchannels()
                    sampwidth = wf.getsampwidth()
                    framerate = wf.getframerate()
                    frames = wf.getnframes()
                    if channels != 1:
                        raise ValueError(f"Expected mono audio, got {channels} channels.")
                    if sampwidth != 2:
                        raise ValueError(f"Expected 16-bit PCM (2 bytes), got {sampwidth} bytes.")
                    if framerate <= 0:
                        raise ValueError(f"Invalid sample rate: {framerate}")
                    measured_duration = frames / float(framerate)
            except Exception as exc:
                logger.warning("WAV header inspection failed on Kokoro response: %s", exc)
                raise TTSProviderResponseError(
                    "Audio response is corrupt or not a valid 16-bit mono PCM WAV.",
                    code="TTS_AUDIO_CORRUPT",
                ) from exc

            if measured_duration > self.config.KOKORO_MAX_AUDIO_DURATION_SECONDS:
                raise TTSProviderResponseError(
                    f"Audio duration ({measured_duration:.1f}s) exceeded maximum allowed limit.",
                    code="TTS_DURATION_EXCEEDED",
                )

            return wav_bytes, measured_duration, framerate

        finally:
            self._semaphore.release()
