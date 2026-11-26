"""
Pydantic schemas for private Moonshine STT service.
Aligned with BreatheWise backend TranscriptResult contracts.
"""

from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class TranscriptionOutcomeEnum(str, Enum):
    SUCCESS = "success"
    NO_SPEECH = "no_speech"


class AudioSegmentDiagnostic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_seconds: float = Field(..., ge=0.0)
    end_seconds: float = Field(..., ge=0.0)
    text: str


class TranscriptResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str
    text: str
    outcome: TranscriptionOutcomeEnum
    language: str = "en"
    audio_duration_seconds: float = Field(..., ge=0.0)
    segments: list[AudioSegmentDiagnostic] | None = None


class HealthResponse(BaseModel):
    status: str
    service: str = "moonshine-stt"


class ReadyResponse(BaseModel):
    ready: bool
    model_arch: str
    language: str
    model_dir: str
    execution_provider: str
