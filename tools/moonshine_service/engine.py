"""
Moonshine Medium Streaming inference engine and WAV validation.
"""

from __future__ import annotations

import array
import io
import logging
import sys
import wave
from pathlib import Path

from moonshine_voice import ModelArch, Transcriber

try:
    from moonshine_service.config import settings
    from moonshine_service.schemas import (
        AudioSegmentDiagnostic,
        TranscriptionOutcomeEnum,
        TranscriptResponse,
    )
except ImportError:
    from tools.moonshine_service.config import settings
    from tools.moonshine_service.schemas import (
        AudioSegmentDiagnostic,
        TranscriptionOutcomeEnum,
        TranscriptResponse,
    )

logger = logging.getLogger("moonshine_service.engine")


class InvalidAudioError(Exception):
    """Raised when uploaded audio is not a valid 16 kHz mono 16-bit PCM WAV."""

    def __init__(self, message: str, code: str = "INVALID_AUDIO"):
        super().__init__(message)
        self.code = code
        self.message = message


class MoonshineEngine:
    def __init__(self) -> None:
        self._transcriber: Transcriber | None = None
        self._ready: bool = False
        self.execution_provider: str = "onnxruntime-cpu (moonshine_voice native)"

    @property
    def is_ready(self) -> bool:
        return self._ready and self._transcriber is not None

    def initialize(self) -> None:
        """
        Validate cached Medium Streaming (arch 5) assets and load Transcriber once.
        Never initiates a network download.
        """
        model_dir: Path = settings.MODEL_DIR
        if not model_dir.exists() or not model_dir.is_dir():
            raise FileNotFoundError(
                f"Cached Moonshine Medium Streaming model directory not found: {model_dir}"
            )
        if not any(model_dir.iterdir()):
            raise FileNotFoundError(
                f"Cached Moonshine Medium Streaming model directory is empty: {model_dir}"
            )

        logger.info(
            "Loading Moonshine Medium Streaming (arch=%d) from %s",
            settings.MODEL_ARCH,
            model_dir,
        )
        self._transcriber = Transcriber(
            model_path=str(model_dir),
            model_arch=ModelArch.MEDIUM_STREAMING,
        )
        self._ready = True
        logger.info("Moonshine Medium Streaming model loaded successfully.")

    def shutdown(self) -> None:
        if self._transcriber is not None:
            try:
                self._transcriber.close()
            except Exception as exc:
                logger.warning("Error closing Moonshine transcriber: %s", exc)
            finally:
                self._transcriber = None
                self._ready = False

    def transcribe_wav_bytes(self, wav_bytes: bytes, request_id: str) -> TranscriptResponse:
        """
        Validate 16 kHz mono 16-bit PCM WAV bytes and run synchronous Moonshine inference.
        """
        if not self.is_ready or self._transcriber is None:
            raise RuntimeError("Moonshine engine is not initialized.")

        samples, duration_seconds = self._decode_pcm16_wav(wav_bytes)
        transcript = self._transcriber.transcribe_without_streaming(
            samples,
            sample_rate=settings.EXPECTED_SAMPLE_RATE,
        )

        segments: list[AudioSegmentDiagnostic] = []
        text_parts: list[str] = []
        for line in getattr(transcript, "lines", []) or []:
            line_text = (getattr(line, "text", "") or "").strip()
            if not line_text:
                continue
            start_s = float(getattr(line, "start_time", 0.0) or 0.0)
            dur_s = float(getattr(line, "duration", 0.0) or 0.0)
            segments.append(
                AudioSegmentDiagnostic(
                    start_seconds=round(max(0.0, start_s), 3),
                    end_seconds=round(max(0.0, start_s + dur_s), 3),
                    text=line_text,
                )
            )
            text_parts.append(line_text)

        full_text = " ".join(text_parts).strip()
        outcome = (
            TranscriptionOutcomeEnum.SUCCESS
            if full_text
            else TranscriptionOutcomeEnum.NO_SPEECH
        )

        return TranscriptResponse(
            request_id=request_id,
            text=full_text,
            outcome=outcome,
            language=settings.LANGUAGE,
            audio_duration_seconds=round(duration_seconds, 3),
            segments=segments or None,
        )

    @staticmethod
    def _decode_pcm16_wav(wav_bytes: bytes) -> tuple[list[float], float]:
        if not wav_bytes:
            raise InvalidAudioError("Uploaded audio file is empty.", code="AUDIO_EMPTY")

        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                sample_rate = wf.getframerate()
                n_frames = wf.getnframes()
                comptype = wf.getcomptype()
                raw_frames = wf.readframes(n_frames)
        except wave.Error as exc:
            raise InvalidAudioError(f"Invalid WAV container: {exc}", code="AUDIO_CORRUPT") from exc

        if comptype != "NONE":
            raise InvalidAudioError(
                f"Unsupported WAV compression '{comptype}'; expected uncompressed PCM.",
                code="UNSUPPORTED_AUDIO_FORMAT",
            )
        if channels != settings.EXPECTED_CHANNELS:
            raise InvalidAudioError(
                f"Expected {settings.EXPECTED_CHANNELS} channel (mono), got {channels}.",
                code="UNSUPPORTED_AUDIO_FORMAT",
            )
        if sample_width != settings.EXPECTED_SAMPLE_WIDTH_BYTES:
            raise InvalidAudioError(
                f"Expected 16-bit PCM (2 bytes/sample), got {sample_width} bytes/sample.",
                code="UNSUPPORTED_AUDIO_FORMAT",
            )
        if sample_rate != settings.EXPECTED_SAMPLE_RATE:
            raise InvalidAudioError(
                f"Expected {settings.EXPECTED_SAMPLE_RATE} Hz sample rate, got {sample_rate} Hz.",
                code="UNSUPPORTED_AUDIO_FORMAT",
            )

        duration_seconds = n_frames / float(sample_rate) if sample_rate > 0 else 0.0
        if duration_seconds > settings.MAX_AUDIO_DURATION_SECONDS:
            raise InvalidAudioError(
                f"Audio duration {duration_seconds:.1f}s exceeds maximum {settings.MAX_AUDIO_DURATION_SECONDS:.1f}s.",
                code="AUDIO_DURATION_EXCEEDED",
            )

        pcm = array.array("h")
        pcm.frombytes(raw_frames)
        if sys.byteorder != "little":
            pcm.byteswap()

        samples = [sample / 32768.0 for sample in pcm]
        return samples, duration_seconds


engine = MoonshineEngine()
