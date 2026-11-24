"""
Voice speech transcription service coordinating audio conversion and Whisper inference (Phase 4A.2).

Orchestrates:
1. Generation of unique request identifier.
2. Creation of isolated request temporary directory beneath .local-ai/tmp/stt/.
3. Streaming upload validation (byte limits).
4. Media inspection and format validation (ffprobe).
5. Audio normalization to 16 kHz mono WAV (ffmpeg).
6. Forwarding to local Whisper adapter.
7. Guarantees complete cleanup of temporary directory in finally block.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import BinaryIO

import httpx

from app.ai.audio import (
    cleanup_request_temp_dir,
    convert_to_wav16k,
    create_request_temp_dir,
    probe_audio,
    stream_and_save_upload,
)
from app.ai.schemas import TranscriptResult
from app.ai.whisper_adapter import WhisperAdapter
from app.core.config import Settings, settings

logger = logging.getLogger(__name__)


class VoiceTranscriptionService:
    def __init__(
        self,
        config: Settings | None = None,
        whisper_adapter: WhisperAdapter | None = None,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.config = config or settings
        self.adapter = whisper_adapter or WhisperAdapter(
            config=self.config, http_client=http_client
        )

    async def transcribe_audio_stream(
        self,
        file_obj: BinaryIO,
        declared_content_type: str | None,
        request_id: str | None = None,
    ) -> TranscriptResult:
        """
        Coordinates full end-to-end transcription pipeline for an incoming audio upload.
        Guarantees cleanup of temporary files regardless of success or error.
        """
        req_id = request_id or uuid.uuid4().hex
        req_dir: Path | None = None

        try:
            req_dir = create_request_temp_dir(req_id)
            raw_upload_path = req_dir / "raw_input"
            normalized_wav_path = req_dir / "normalized_16k.wav"

            # 1. Stream upload and enforce byte limit
            await stream_and_save_upload(
                file_obj=file_obj,
                dest_path=raw_upload_path,
                max_bytes=self.config.WHISPER_MAX_UPLOAD_BYTES,
            )

            # 2. Inspect media with ffprobe
            metadata = await probe_audio(
                file_path=raw_upload_path,
                declared_content_type=declared_content_type,
                timeout_seconds=self.config.WHISPER_CONVERSION_TIMEOUT_SECONDS,
            )

            # 3. Normalize to 16kHz mono WAV via ffmpeg and obtain exact audio duration
            wav_duration = await convert_to_wav16k(
                input_path=raw_upload_path,
                output_path=normalized_wav_path,
                timeout_seconds=self.config.WHISPER_CONVERSION_TIMEOUT_SECONDS,
            )

            effective_duration = wav_duration if wav_duration > 0.0 else metadata.duration_seconds

            # 4. Invoke local Whisper adapter
            result = await self.adapter.transcribe_file(
                audio_wav_path=normalized_wav_path,
                duration_seconds=effective_duration,
                request_id=req_id,
                language="en",
            )
            return result

        finally:
            # 5. Clean up temporary files
            cleanup_request_temp_dir(req_dir)
