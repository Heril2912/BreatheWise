"""
Whisper STT HTTP adapter communicating with local whisper-server (Phase 4A.2).

Adheres strictly to Phase 4A.2 specifications:
- Loopback base URL only (http://127.0.0.1:8178 by default). Never accepts provider URL from upload request.
- Validates loopback configuration to prevent accidental remote or internal network exposure.
- Bounded concurrency with queue timeout (single active inference default).
- Calls demonstrated POST /inference endpoint with multipart file, language=en, response_format=json.
- Returns strict TranscriptResult distinguishing 'finalized recognition' from 'user-reviewed transcript'.
- Maps empty string to no_speech.
- Reuses shared httpx.AsyncClient without following redirects.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.ai.exceptions import (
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


def validate_whisper_base_url(url_str: str) -> str:
    """
    Validates that the Whisper server URL is strictly configured to a loopback address.
    Rejects remote or arbitrary network targets.
    """
    parsed = urlparse(url_str)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Invalid Whisper URL scheme: {parsed.scheme}")

    hostname = (parsed.hostname or "").lower()
    if hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(
            f"Security restriction: Whisper base URL must be loopback (127.0.0.1 / localhost), got '{hostname}'"
        )
    return url_str.rstrip("/")


class WhisperAdapter:
    """
    HTTP client adapter for local whisper-server /inference endpoint.
    Maintains a concurrency semaphore to prevent overwhelming single-threaded Whisper CPU inference.
    """

    def __init__(
        self,
        config: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.config = config or settings
        self._custom_client = http_client
        self._semaphore = asyncio.Semaphore(self.config.WHISPER_MAX_CONCURRENT_REQUESTS)

    def _get_client(self) -> httpx.AsyncClient:
        if self._custom_client is not None:
            return self._custom_client
        # Dedicated or shared client configuration
        timeout = httpx.Timeout(
            connect=self.config.WHISPER_CONNECT_TIMEOUT_SECONDS,
            read=self.config.WHISPER_INFERENCE_TIMEOUT_SECONDS,
            write=self.config.WHISPER_INFERENCE_TIMEOUT_SECONDS,
            pool=self.config.WHISPER_TOTAL_TIMEOUT_SECONDS,
        )
        return httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,  # Security: never follow redirects
        )

    async def transcribe_file(
        self,
        audio_wav_path: Path,
        duration_seconds: float,
        request_id: str,
        *,
        language: str = "en",
        client: httpx.AsyncClient | None = None,
    ) -> TranscriptResult:
        """
        Transcribes a normalized 16kHz mono WAV file using local whisper-server.
        Acquires bounded concurrency semaphore before issuing request.
        """
        if not self.config.WHISPER_ENABLED:
            from app.ai.exceptions import ProviderDisabledError

            raise ProviderDisabledError(
                "Whisper speech transcription is disabled in configuration."
            )

        validated_base = validate_whisper_base_url(self.config.WHISPER_BASE_URL)
        endpoint = f"{validated_base}/inference"

        # Concurrency / capacity control
        try:
            await asyncio.wait_for(
                self._semaphore.acquire(),
                timeout=self.config.WHISPER_MAX_QUEUE_WAIT_SECONDS,
            )
        except TimeoutError:
            logger.warning(
                "Whisper transcription queue exhausted for request %s", request_id
            )
            raise SpeechProviderBusyError()

        manage_client = client is None and self._custom_client is None
        active_client = client or self._get_client()

        try:
            if not audio_wav_path.exists():
                raise SpeechProviderResponseError(
                    "Audio WAV file for inference does not exist."
                )

            # Read audio data into memory for multipart delivery
            audio_bytes = audio_wav_path.read_bytes()

            files = {
                "file": ("audio.wav", audio_bytes, "audio/wav"),
            }
            data = {
                "language": language,
                "response_format": "json",
            }

            try:
                response = await active_client.post(
                    endpoint,
                    files=files,
                    data=data,
                )
            except (httpx.ConnectError, httpx.NetworkError) as exc:
                logger.warning(
                    "Failed to connect to whisper-server at %s: %s", endpoint, exc
                )
                raise SpeechProviderUnavailableError(
                    f"Whisper speech service is unreachable at {self.config.WHISPER_BASE_URL}."
                ) from exc
            except (TimeoutError, httpx.TimeoutException) as exc:
                logger.warning(
                    "Whisper transcription request timed out for request %s: %s",
                    request_id,
                    exc,
                )
                raise SpeechProviderTimeoutError() from exc
            except Exception as exc:
                logger.warning(
                    "Unexpected error communicating with whisper-server: %s", exc
                )
                raise SpeechProviderUnavailableError(
                    "Error communicating with speech service."
                ) from exc

            if response.status_code != 200:
                logger.warning(
                    "Whisper returned HTTP %s for request %s: %s",
                    response.status_code,
                    request_id,
                    response.text[:200],
                )
                if response.status_code == 503 or response.status_code == 429:
                    raise SpeechProviderBusyError()
                raise SpeechProviderResponseError(
                    f"Speech provider returned HTTP {response.status_code}."
                )

            try:
                res_json = response.json()
            except Exception as exc:
                logger.warning(
                    "Whisper returned non-JSON response: %s", response.text[:200]
                )
                raise SpeechProviderResponseError(
                    "Whisper response was not valid JSON."
                ) from exc

            if not isinstance(res_json, dict):
                raise SpeechProviderResponseError(
                    "Whisper response JSON is not an object."
                )

            raw_text = res_json.get("text", "")
            if not isinstance(raw_text, str):
                raw_text = str(raw_text)

            cleaned_text = raw_text.strip()

            # Segments extraction if provided by whisper-server
            segments_out: list[AudioSegmentDiagnostic] | None = None
            raw_segments = res_json.get("segments")
            if isinstance(raw_segments, list):
                segments_out = []
                for s in raw_segments:
                    if isinstance(s, dict):
                        segments_out.append(
                            AudioSegmentDiagnostic(
                                start_second=s.get("t0") or s.get("start"),
                                end_second=s.get("t1") or s.get("end"),
                                text=s.get("text"),
                            )
                        )

            # Map outcome: empty string maps to no_speech
            if not cleaned_text:
                outcome = TranscriptionOutcomeEnum.NO_SPEECH
            else:
                outcome = TranscriptionOutcomeEnum.SUCCESS

            return TranscriptResult(
                request_id=request_id,
                text=cleaned_text,
                outcome=outcome,
                language=language,
                audio_duration_seconds=duration_seconds,
                segments=segments_out if segments_out else None,
            )

        finally:
            self._semaphore.release()
            if manage_client:
                await active_client.aclose()
