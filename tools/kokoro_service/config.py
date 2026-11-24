"""
Configuration settings for private Kokoro TTS service.
"""

from __future__ import annotations

import os
from pathlib import Path
from pydantic import BaseModel, Field

# Locate repository root relative to this file:
# tools/kokoro_service/config.py -> ../.. -> Repo Root
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
LOCAL_AI_DIR = REPO_ROOT / ".local-ai"


class KokoroServiceSettings(BaseModel):
    # Host and port binding
    HOST: str = "127.0.0.1"
    PORT: int = 7861

    # Security token for loopback authorization
    # If empty or not set, authorization header check is disabled (development convenience),
    # but when set, Bearer token must match constant-time.
    SERVICE_TOKEN: str = Field(default_factory=lambda: os.getenv("KOKORO_SERVICE_TOKEN", ""))

    # Paths and Cache
    REPO_ROOT_PATH: Path = REPO_ROOT
    HF_HOME: Path = LOCAL_AI_DIR / "cache" / "huggingface"
    TORCH_HOME: Path = LOCAL_AI_DIR / "cache" / "torch"

    # Model settings
    MODEL_REPO_ID: str = "hexgrad/Kokoro-82M"
    MODEL_DEVICE: str = "cpu"
    LANG_CODE: str = "a"
    DEFAULT_VOICE: str = "af_heart"
    ALLOWED_VOICES: list[str] = Field(default_factory=lambda: ["af_heart"])
    SAMPLE_RATE: int = 24000

    # Bounds & Concurrency limits
    MAX_TEXT_LENGTH: int = 1000
    MIN_SPEED: float = 0.8
    MAX_SPEED: float = 1.2
    MAX_AUDIO_DURATION_SECONDS: float = 60.0
    MAX_AUDIO_BYTES: int = 5 * 1024 * 1024  # 5 MB mono WAV limit
    SYNTHESIS_TIMEOUT_SECONDS: float = 30.0

    # Capacity
    MAX_WAITING_REQUESTS: int = 4


settings = KokoroServiceSettings()
