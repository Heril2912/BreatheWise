"""
Pydantic schemas for private Kokoro TTS service request and health contracts.
"""

from __future__ import annotations

import re
from pydantic import BaseModel, ConfigDict, Field, field_validator
try:
    from kokoro_service.config import settings
except ImportError:
    from tools.kokoro_service.config import settings


class SynthesizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, max_length=settings.MAX_TEXT_LENGTH)
    voice: str = Field(default=settings.DEFAULT_VOICE)
    speed: float = Field(default=1.0, ge=settings.MIN_SPEED, le=settings.MAX_SPEED)
    request_id: str | None = Field(default=None, max_length=128)

    @field_validator("text")
    @classmethod
    def validate_text_not_empty(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Input text cannot be empty or whitespace.")
        return s

    @field_validator("voice")
    @classmethod
    def validate_voice_allowlist(cls, v: str) -> str:
        v_clean = v.strip().lower()
        if v_clean not in settings.ALLOWED_VOICES:
            raise ValueError(f"Voice '{v}' is not in allowlisted voices: {settings.ALLOWED_VOICES}")
        return v_clean

    @field_validator("request_id")
    @classmethod
    def validate_safe_request_id(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_clean = v.strip()
        if not v_clean:
            return None
        # Safe alphanumeric identifier with dash/underscore
        if not re.match(r"^[a-zA-Z0-9_\-\.:]{1,128}$", v_clean):
            raise ValueError("request_id must contain only alphanumeric characters, dashes, dots, colons, or underscores.")
        return v_clean


class HealthResponse(BaseModel):
    status: str
    service: str = "kokoro-tts"
    model_loaded: bool
