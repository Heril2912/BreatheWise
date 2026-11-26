"""
Configuration settings for private Moonshine Medium Streaming STT service.
"""

from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel, Field

# Locate repository root relative to this file:
# tools/moonshine_service/config.py -> ../.. -> Repo Root
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
LOCAL_AI_DIR = REPO_ROOT / ".local-ai"


class MoonshineServiceSettings(BaseModel):
    # Host and port binding
    HOST: str = "127.0.0.1"
    PORT: int = 8178

    # Security token for loopback authorization (disabled when empty)
    SERVICE_TOKEN: str = Field(default_factory=lambda: os.getenv("MOONSHINE_SERVICE_TOKEN", ""))

    # Paths and cached model directory (no runtime downloads)
    REPO_ROOT_PATH: Path = REPO_ROOT
    MOONSHINE_CACHE_DIR: Path = LOCAL_AI_DIR / "models" / "stt" / "moonshine"
    MODEL_DIR: Path = (
        LOCAL_AI_DIR
        / "models"
        / "stt"
        / "moonshine"
        / "download.moonshine.ai"
        / "model"
        / "medium-streaming-en"
        / "quantized_26_11_02"
    )

    # Model settings
    LANGUAGE: str = "en"
    MODEL_ARCH: int = 5  # ModelArch.MEDIUM_STREAMING

    # Accepted WAV format (matches BreatheWise backend normalization)
    EXPECTED_SAMPLE_RATE: int = 16000
    EXPECTED_CHANNELS: int = 1
    EXPECTED_SAMPLE_WIDTH_BYTES: int = 2  # 16-bit PCM

    # Bounds & Concurrency limits
    MAX_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB
    MAX_AUDIO_DURATION_SECONDS: float = 120.0  # 2 minutes
    TRANSCRIBE_TIMEOUT_SECONDS: float = 30.0
    MAX_WAITING_REQUESTS: int = 4


settings = MoonshineServiceSettings()
