# BreatheWise Phase 8A.1 Handoff: Whisper Removal

## 1. Removed Integration Files and Configuration
- Deleted `backend/app/ai/whisper_adapter.py`.
- Updated `backend/app/core/config.py`:
  - Removed `WHISPER_ENABLED`, `WHISPER_BASE_URL`, `WHISPER_CONNECT_TIMEOUT_SECONDS`, `WHISPER_INFERENCE_TIMEOUT_SECONDS`, `WHISPER_TOTAL_TIMEOUT_SECONDS`, `WHISPER_MAX_CONCURRENT_REQUESTS`, and `WHISPER_MAX_QUEUE_WAIT_SECONDS`.
  - Renamed generic STT audio pipeline settings to `STT_MAX_UPLOAD_BYTES`, `STT_MAX_AUDIO_DURATION_SECONDS`, `STT_CONVERSION_TIMEOUT_SECONDS`, `STT_TEMP_DIR`, and `STT_CLEANUP_STALE_MINUTES`.
- Updated `backend/app/ai/audio.py`, `backend/app/ai/exceptions.py`, `backend/app/ai/schemas.py`, `backend/app/ai/router.py`, and `backend/app/ai/voice_service.py` to remove `WhisperAdapter` wiring and Whisper-specific comments/docstrings.
- Updated `frontend/src/api/assistant.ts` and `frontend/src/features/planner/voice/VoiceRecordingSection.tsx` to remove Whisper-specific UI copy and disable the record button during the temporary STT migration gap.
- Updated `backend/tests/test_voice_transcription.py` to remove `WhisperAdapter` tests and verify the temporary `503 SPEECH_PROVIDER_UNAVAILABLE` response and generic `STT_*` config/temp-dir helpers.

## 2. Deleted Project-Owned Model/VAD Assets
- Deleted `.local-ai/models/stt/ggml-silero-v6.2.0.bin` (project-owned Silero VAD binary used by `whisper-server`).
- Removed the project-local symlink `.local-ai/models/stt/ggml-small.en.bin` (target `/Users/herilvyas/Desktop/AI-Hiring/models/whisper/ggml-small.en.bin` was NOT deleted).

## 3. Preserved Shared or Uncertain Assets
- `/Users/herilvyas/Desktop/AI-Hiring/models/whisper/ggml-small.en.bin`: External `AI-Hiring` model file; preserved untouched.
- `.local-ai/kvenv`, `.local-ai/kokoro_preview.py`, `.local-ai/models/tts`, `.local-ai/cache/huggingface`, `.local-ai/cache/pip`, `.local-ai/tmp/gradio`: Kokoro TTS and shared caches; preserved untouched.
- `.local-ai/tmp/stt`: Preserved as the generic STT temporary audio directory.
- Historical handoff documents under `docs/Backend/` and `docs/voice-assistant/phase-7*-handoff.md`: Preserved untouched.

## 4. Temporary Speech-Input Behavior
- `POST /api/v1/households/{household_id}/assistant/transcribe` remains wired with authentication, CSRF, and household membership checks, and returns HTTP `503` with `{"detail": {"code": "SPEECH_PROVIDER_UNAVAILABLE", "message": "Speech input is temporarily unavailable while speech-to-text is being migrated."}}`.
- Frontend `VoiceRecordingSection.tsx` disables the record button ("Speech Input Unavailable") and displays a migration notice directing users to typed input.
- Typed conversation and Kokoro TTS playback remain intact.

## 5. Verification Results and Remaining Limitations
- `git grep -i "whisper" -- backend/ frontend/`: Only the header comment in `backend/tests/test_voice_transcription.py` ("Whisper removed, Moonshine pending") remains.
- `backend/.venv/bin/pytest backend/tests/test_voice_transcription.py -q`: 3 passed in 0.12s.
- `cd frontend && npm run build`: Passed (`tsc -b && vite build`).
- `cd frontend && npm run lint`: Passed (`oxlint src`: 0 errors, 25 pre-existing warnings).
- Limitation: Speech-to-text is intentionally unavailable until Phase 8A.2 installs and wires Moonshine Medium Streaming.

## 6. Integration Boundary & Environment Facts for Phase 8A.2 (Moonshine)
- **STT Endpoint**: `POST /api/v1/households/{household_id}/assistant/transcribe` (`backend/app/ai/router.py`), returning `TranscriptResult` (`backend/app/ai/schemas.py`).
- **Service Boundary**: `VoiceTranscriptionService.transcribe_audio_stream` in `backend/app/ai/voice_service.py`, with generic audio validation/normalization helpers in `backend/app/ai/audio.py` (`stream_and_save_upload`, `probe_audio`, `convert_to_wav16k`, `create_request_temp_dir`, `cleanup_request_temp_dir`).
- **macOS & Architecture**: macOS 27.0.1 (Build `26A434`), `arm64`.
- **System Python**: `/opt/homebrew/bin/python3` (`Python 3.14.6`).
- **Backend Interpreter**: `backend/.venv/bin/python` (`Python 3.14.6`).
- **Existing `.local-ai` Paths**: `.local-ai/models/stt/` (empty), `.local-ai/tmp/stt/` (empty), `.local-ai/kvenv/`, `.local-ai/cache/`.
- **Previous STT Port**: `8178` (was `WHISPER_BASE_URL=http://127.0.0.1:8178`; available for reuse if desired).
