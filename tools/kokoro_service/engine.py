"""
Model lifecycle and synthesis engine for Kokoro TTS.
Runs inside .local-ai/kvenv.
"""

from __future__ import annotations

import io
import logging
import os
import time
import wave
from typing import Any, Tuple
import numpy as np

try:
    from kokoro_service.config import settings
except ImportError:
    from tools.kokoro_service.config import settings

logger = logging.getLogger("kokoro_service.engine")

# Set cache environment variables before Kokoro/HuggingFace imports
os.environ["HF_HOME"] = str(settings.HF_HOME)
os.environ["TORCH_HOME"] = str(settings.TORCH_HOME)


class KokoroEngine:
    """
    Manages single KPipeline instance loaded during process lifespan.
    Offloads synchronous synthesis to bounded executor.
    """

    def __init__(self) -> None:
        self.pipeline: Any = None
        self._is_ready: bool = False
        self._initialization_error: str | None = None

    @property
    def is_ready(self) -> bool:
        return self._is_ready and self.pipeline is not None

    def initialize(self) -> None:
        """
        Initializes KPipeline. Called synchronously in worker thread during lifespan startup.
        """
        logger.info("Initializing Kokoro KPipeline (device: %s, model: %s)...", settings.MODEL_DEVICE, settings.MODEL_REPO_ID)
        t0 = time.time()
        try:
            from kokoro import KPipeline

            self.pipeline = KPipeline(
                lang_code=settings.LANG_CODE,
                repo_id=settings.MODEL_REPO_ID,
                device=settings.MODEL_DEVICE,
            )
            self._is_ready = True
            logger.info("Kokoro KPipeline successfully loaded in %.2fs.", time.time() - t0)
        except Exception as exc:
            self._is_ready = False
            self._initialization_error = str(exc)
            logger.error("Failed to initialize Kokoro KPipeline: %s", exc, exc_info=True)
            raise

    def synthesize_wav(self, text: str, voice: str, speed: float) -> Tuple[bytes, float, int]:
        """
        Generates 24 kHz mono 16-bit PCM WAV bytes from text.
        Enforces duration and byte bounds iteratively across generated chunks.
        Returns: (wav_bytes, duration_seconds, sample_rate)
        """
        if not self.is_ready:
            raise RuntimeError("Kokoro engine is not initialized or failed to load.")

        sample_rate = settings.SAMPLE_RATE
        max_duration = settings.MAX_AUDIO_DURATION_SECONDS
        max_samples = int(max_duration * sample_rate)

        chunks: list[np.ndarray] = []
        total_samples = 0

        # KPipeline yields (graphemes, phonemes, audio_tensor)
        for _, _, audio in self.pipeline(text, voice=voice, speed=float(speed)):
            if audio is None:
                continue

            arr = audio.detach().cpu().numpy()
            if arr.size == 0:
                continue

            # Ensure 1D float32
            if arr.ndim > 1:
                arr = arr.flatten()

            chunks.append(arr)
            total_samples += arr.size

            if total_samples > max_samples:
                raise ValueError(
                    f"Generated audio exceeded maximum allowable duration of {max_duration:.1f}s."
                )

        if not chunks or total_samples == 0:
            raise ValueError("No audio samples were generated for the provided text.")

        concatenated = np.concatenate(chunks)
        duration_seconds = len(concatenated) / float(sample_rate)

        # Convert float32 [-1.0, 1.0] to int16 PCM [-32768, 32767]
        clipped = np.clip(concatenated, -1.0, 1.0)
        int16_audio = (clipped * 32767.0).astype(np.int16)

        # Encode to in-memory WAV
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, "wb") as wf:
            wf.setnchannels(1)  # mono
            wf.setsampwidth(2)  # 16-bit = 2 bytes
            wf.setframerate(sample_rate)
            wf.writeframes(int16_audio.tobytes())

        wav_bytes = wav_buffer.getvalue()

        if len(wav_bytes) > settings.MAX_AUDIO_BYTES:
            raise ValueError(
                f"Generated WAV size ({len(wav_bytes)} bytes) exceeds maximum limit ({settings.MAX_AUDIO_BYTES} bytes)."
            )

        return wav_bytes, duration_seconds, sample_rate


# Process-wide engine instance
engine = KokoroEngine()
