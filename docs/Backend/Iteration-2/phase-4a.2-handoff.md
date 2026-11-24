# BreatheWise Iteration 2, Voice Phase 4A.2 — Backend Transcription Integration Handoff

**Document Version:** 1.0  
**Date:** 2026-11-24  
**Working Branch:** `backend-ai`  
**Checkpoint:** Phase 4A.2 — Backend transcription integration (Audio upload → validation/conversion → private Whisper request → transcript response)  

---

## 1. Implemented Endpoint & Response Contract

### Endpoint
- **HTTP Method & Path:** `POST /api/v1/households/{household_id}/assistant/transcribe`
- **Authentication & Security:**
  - Authenticated session cookie (`bw_session`) or Bearer token via `get_current_user_and_session`.
  - CSRF header (`X-CSRF-Token`) and cookie (`bw_csrf`) validation via `verify_csrf`.
  - Origin validation against `settings.FRONTEND_ORIGIN` and `http://localhost:5173`.
  - Household authorization: Active membership required via `ActivityService.verify_active_membership`. Returns `HTTP 404 Not Found` for non-members to prevent leaking household existence.
- **Request Form:**
  - `multipart/form-data` with a single file parameter named `file`.
  - Declared MIME type validated together with actual `ffprobe` media container inspection.
- **No Mutation Guarantee:**
  - Does **not** create conversation turns, does **not** interpret actions, and does **not** create or mutate activities or proposals.
  - Distinguishes "finalized recognized text" from "user-reviewed transcript."

### Strict Internal Response Contract (`TranscriptResult`)
```json
{
  "request_id": "c1f7a0b382ef45b4b1a4097eec4319a2",
  "text": "at a walk tomorrow at 7 morning.",
  "outcome": "success",
  "language": "en",
  "audio_duration_seconds": 3.454688,
  "segments": [
    {
      "start_second": 0.0,
      "end_second": 3.4,
      "text": " at a walk tomorrow at 7 morning."
    }
  ]
}
```
- `request_id`: Correlating unique UUID hex per request.
- `text`: Finalized recognized text stripped of leading/trailing whitespace.
- `outcome`: Explicit enum `success` or `no_speech`. An empty transcript maps to `no_speech` with `text: ""`.
- `language`: Initially `"en"`.
- `audio_duration_seconds`: Measured input audio duration in seconds.
- `segments`: Optional segment timings/diagnostics only populated when actually returned by the provider.

---

## 2. Configuration & Provisional Limits

Configured in `Settings` (`backend/app/core/config.py`):
| Setting | Default | Description |
|---|---|---|
| `WHISPER_ENABLED` | `True` | Flag to enable/disable local Whisper integration. |
| `WHISPER_BASE_URL` | `http://127.0.0.1:8178` | Private loopback URL. Validated to reject remote URLs. |
| `WHISPER_CONNECT_TIMEOUT_SECONDS` | `3.0` | Timeout connecting to loopback whisper-server. |
| `WHISPER_INFERENCE_TIMEOUT_SECONDS` | `15.0` | Read/write timeout for /inference processing. |
| `WHISPER_TOTAL_TIMEOUT_SECONDS` | `18.0` | Pool timeout ceiling for Whisper HTTP requests. |
| `WHISPER_MAX_UPLOAD_BYTES` | `10485760` (10 MB) | Enforced during chunked stream reading. |
| `WHISPER_MAX_AUDIO_DURATION_SECONDS` | `120.0` (2 min) | Inspected via ffprobe format/stream duration. |
| `WHISPER_CONVERSION_TIMEOUT_SECONDS` | `10.0` | Subprocess timeout for ffprobe and ffmpeg commands. |
| `WHISPER_MAX_CONCURRENT_REQUESTS` | `1` | Async semaphore limiting simultaneous local inferences. |
| `WHISPER_MAX_QUEUE_WAIT_SECONDS` | `5.0` | Queue wait time before returning HTTP 503 Busy. |
| `WHISPER_TEMP_DIR` | `.local-ai/tmp/stt` | Dedicated ignored directory beneath project root. |
| `WHISPER_CLEANUP_STALE_MINUTES` | `60` | Startup/recovery age threshold for stale directories. |

---

## 3. Changed Files & Dependency Changes

### Changed Files:
1. `backend/app/core/config.py`: Added Whisper settings and default limits.
2. `backend/app/ai/exceptions.py`: Added voice and speech errors (`AudioPayloadTooLargeError`, `AudioDurationExceededError`, `UnsupportedAudioFormatError`, `AudioCorruptError`, `AudioConversionTimeoutError`, `SpeechProviderUnavailableError`, `SpeechProviderTimeoutError`, `SpeechProviderBusyError`, `SpeechProviderResponseError`).
3. `backend/app/ai/schemas.py`: Added `TranscriptionOutcomeEnum`, `AudioSegmentDiagnostic`, and `TranscriptResult`.
4. `backend/app/ai/router.py`: Added `POST /api/v1/households/{household_id}/assistant/transcribe` endpoint with authentication, CSRF, and membership checks.
5. `backend/app/main.py`: Hooked `cleanup_stale_temp_dirs()` into FastAPI startup lifespan.

### New Modules:
1. `backend/app/ai/audio.py`: Upload streaming byte cap enforcement, container validation, ffprobe media inspection, ffmpeg 16 kHz mono WAV normalization, isolated temp directory lifecycle, and stale cleanup.
2. `backend/app/ai/whisper_adapter.py`: HTTP adapter for local `whisper-server` `/inference` endpoint, concurrency semaphore, loopback validation, response normalization, and error translation.
3. `backend/app/ai/voice_service.py`: Pipeline coordinator executing upload streaming, media inspection, conversion, inference, and guaranteed temp file cleanup.
4. `backend/tests/test_voice_transcription.py`: 17 comprehensive deterministic tests covering security, upload bounds, media validation, adapter responses, and endpoint behaviors.

### Dependency Changes:
- Enabled `python-multipart` (0.0.34) in backend environment for FastAPI multipart form parsing.

---

## 4. Checks Actually Run and Results

### Test Suite Execution:
```bash
backend/.venv/bin/pytest backend/tests/test_voice_transcription.py backend/tests/test_assistant_api.py backend/tests/test_activities_http.py
```
**Results:** `34 passed in 2.87s`
- 17 voice transcription tests:
  - Loopback URL validation (acceptance of 127.0.0.1/localhost, rejection of remote hosts).
  - Stream reading size cap enforcement and immediate file deletion.
  - Stale directory cleanup with mtime cutoff.
  - Whisper adapter success response parsing and segment mapping.
  - Empty provider transcript mapping to `no_speech`.
  - Provider unavailable (HTTP 503) and timeout (HTTP 504) handling.
  - Concurrency queue saturation (HTTP 503 busy).
  - Unauthenticated access rejection (HTTP 401).
  - CSRF missing header/cookie rejection (HTTP 403).
  - Non-member household rejection (HTTP 404).
  - Full valid flow (HTTP 200).
  - Payload too large (HTTP 413).
  - Unsupported media format (HTTP 415).
  - Corrupt media payload (HTTP 422).
- 10 assistant interpretation tests (`test_assistant_api.py`): All passed.
- 7 activities HTTP tests (`test_activities_http.py`): All passed.

---

## 5. Exact Authenticated Smoke-Test Procedure

### 1. Start External Whisper Server (in a separate terminal)
From project root:
```bash
whisper-server \
  --host 127.0.0.1 \
  --port 8178 \
  --model .local-ai/models/stt/ggml-small.en.bin \
  --language en \
  --vad \
  --vad-model .local-ai/models/stt/ggml-silero-v6.2.0.bin
```

### 2. Run Authenticated Smoke Test via cURL
```bash
# 1. Log in and capture cookies + CSRF token
LOGIN_RES=$(curl -s -c cookies.txt -b cookies.txt -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"your_user@example.com","password":"your_password"}')

CSRF_TOKEN=$(grep bw_csrf cookies.txt | awk '{print $7}')

# 2. Transcribe audio sample
curl -i -b cookies.txt \
  -X POST "http://localhost:8000/api/v1/households/<YOUR_HOUSEHOLD_ID>/assistant/transcribe" \
  -H "X-CSRF-Token: $CSRF_TOKEN" \
  -F "file=@.local-ai/audio/input/stt-check.wav;type=audio/wav"
```

---

## 6. Temporary-File Cleanup Behavior and Limitations

1. **Dedicated Per-Request Directory:**
   - Every request creates an isolated directory: `.local-ai/tmp/stt/req_<request_id>/`.
   - Raw input and converted 16 kHz WAV are written inside this directory.
   - Guaranteed `finally` block in `voice_service.py` calls `shutil.rmtree` on this directory after inference succeeds or fails.
2. **Framework Spooled Files:**
   - The Starlette `UploadFile` is explicitly closed in `finally` in `router.py`, cleaning any temporary spooled file on disk.
3. **Startup Stale Cleanup:**
   - On application startup, `cleanup_stale_temp_dirs()` purges any request directories older than 60 minutes left behind by ungraceful server terminations.
4. **Single-Worker Concurrency Limitation:**
   - The concurrency semaphore (`WHISPER_MAX_CONCURRENT_REQUESTS=1`) is process-local. It protects the local single-worker backend. If multiple backend workers are spawned, global inference concurrency would require an external lock or proxy.

---

## 7. Pending VAD Evidence and Known Transcription Error

1. **VAD Execution Evidence:**
   - As observed in Phase 4A.1, `whisper-server` accepts `--vad` and `--vad-model .local-ai/models/stt/ggml-silero-v6.2.0.bin` at startup.
   - However, server inference logs did not explicitly print a discrete VAD confirmation log line during inference in 4A.1. Actual VAD execution remains to be confirmed from server debug logs under noisy or silent audio samples.
2. **Known Transcription Accuracy Note:**
   - In 4A.1, the phrase "schedule a walk tomorrow at 7 in the morning" was transcribed by `ggml-small.en` as `" at a walk tomorrow at 7 morning.\n"`.
   - The contract normalizes and strips this to `"at a walk tomorrow at 7 morning."`.
   - The backend delivers this finalized text directly without guessing, fixing, or interpreting it.

---

## 8. Clear Boundary

- **Phase 4A.2 complete:** Backend transcription integration is finished, secured, and tested.
- **Phase 4A.3:** Frontend microphone capture, audio recording controls, and integration with `POST /api/v1/households/{household_id}/assistant/transcribe` will begin in 4A.3.
