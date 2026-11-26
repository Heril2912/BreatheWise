# BreatheWise Phase 8A.3 Handoff: Moonshine Backend/Frontend Integration & `bw-stt` Launcher

## 1. Integration Files & Request Path
- **Request Path**:
  `Browser (MediaRecorder) → POST /api/v1/households/{household_id}/assistant/transcribe → VoiceTranscriptionService (ffprobe + ffmpeg 16kHz mono PCM WAV) → MoonshineAdapter → http://127.0.0.1:8178/transcribe (tools/moonshine_service) → TranscriptResult → POST /api/v1/households/{household_id}/assistant/turns`
- **Backend Files**:
  - `backend/app/ai/moonshine_adapter.py`: `MoonshineAdapter` (loopback validation, optional `Authorization: Bearer <MOONSHINE_SERVICE_TOKEN>`, no browser cookies, maps HTTP/timeout/connection errors to `SpeechProvider*` exceptions, maps `start_seconds`/`end_seconds` to `AudioSegmentDiagnostic`).
  - `backend/app/ai/voice_service.py`: `VoiceTranscriptionService` wired to `MoonshineAdapter` with `STT_*` limits and `cleanup_request_temp_dir` in `finally`.
  - `backend/app/core/config.py`: Added `MOONSHINE_ENABLED`, `MOONSHINE_BASE_URL` (`http://127.0.0.1:8178`), `MOONSHINE_SERVICE_TOKEN`, `MOONSHINE_CONNECT_TIMEOUT_SECONDS`, `MOONSHINE_INFERENCE_TIMEOUT_SECONDS`, `MOONSHINE_TOTAL_TIMEOUT_SECONDS`.
- **Frontend Files**:
  - `frontend/src/features/planner/voice/VoiceRecordingSection.tsx`: Re-enabled "Record Voice Note" button and updated 503 unavailable message to reference `bw-stt`.

## 2. Foreground Launcher (`tools/bw-stt`)
- **Start Command** (no venv activation required):
  ```bash
  ./tools/bw-stt
  ```
- **Stop Command**: Press `Ctrl+C` in the terminal running `./tools/bw-stt`.
- **Optional `~/.zshrc` Function** (add manually; if you had an older Whisper `bw-stt` alias/function, replace it):
  ```zsh
  bw-stt() {
    (
      cd "/Users/herilvyas/Desktop/BreatheWise" || return
      ./tools/bw-stt
    )
  }
  ```

## 3. Verification Results
- **Executed**:
  - `chmod +x tools/bw-stt`
  - `backend/.venv/bin/pytest backend/tests/test_voice_transcription.py -q`: 5 passed in 0.12s (covers `MoonshineAdapter` success/no_speech/busy/unavailable/timeout, loopback validation, auth enforcement, and `STT_*` temp-dir cleanup).
  - `cd frontend && npm run build`: Passed (`tsc -b && vite build`).
  - `cd frontend && npm run lint`: Passed (`oxlint src`: 0 errors, 25 pre-existing warnings).
- **Pending Manual Checks** (requires running services + browser microphone):
  1. Start `./tools/bw-stt` in a terminal, verify `curl -s http://127.0.0.1:8178/ready` returns `ready: true`.
  2. In the BreatheWise UI, record a short English voice request (e.g., "Schedule a walk tomorrow"), confirm transcript review & turn submission, and test a follow-up.
  3. Record silence and verify `no_speech` creates no turn.
  4. Stop `./tools/bw-stt` with `Ctrl+C`, attempt a recording, verify controlled unavailable error while typed conversation & Kokoro remain usable, then restart `./tools/bw-stt` and verify recovery.

## 4. Remaining Phase 8A Limitations
- Audio transport is upload-based (records a complete utterance, then uploads to `/transcribe`), not live WebSocket browser streaming.
- Speech-to-text is English-only (`language="en"`).
