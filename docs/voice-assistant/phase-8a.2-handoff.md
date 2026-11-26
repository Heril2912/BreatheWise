# BreatheWise Phase 8A.2 Handoff: Moonshine Medium Streaming STT Service

## 1. Environment & Package Versions
- **Venv**: `.local-ai/stt-venv` (`Python 3.12.16`)
- **Packages** (`tools/moonshine_service/requirements.txt`):
  - `moonshine-voice==0.1.6`
  - `fastapi==0.165.0`
  - `uvicorn==0.54.0`
  - `python-multipart==0.0.34`
- **Execution Provider**: `onnxruntime-cpu (moonshine_voice native)`

## 2. Cached Model Directory & Architecture
- **Model Directory**: `.local-ai/models/stt/moonshine/download.moonshine.ai/model/medium-streaming-en/quantized_26_11_02`
- **Architecture**: `ModelArch.MEDIUM_STREAMING` (`5`), language `en`.
- **Startup Behavior**: Validates that `MODEL_DIR` exists and is non-empty; never initiates a network download.

## 3. Service Source Files & Configuration
- `tools/moonshine_service/__init__.py`
- `tools/moonshine_service/config.py`: `HOST=127.0.0.1`, `PORT=8178`, `MOONSHINE_SERVICE_TOKEN` (optional Bearer token), `MAX_UPLOAD_BYTES=10485760` (10 MB), `MAX_AUDIO_DURATION_SECONDS=120.0`, `TRANSCRIBE_TIMEOUT_SECONDS=30.0`, `MAX_WAITING_REQUESTS=4`.
- `tools/moonshine_service/schemas.py`: `HealthResponse`, `ReadyResponse`, `TranscriptResponse`, `TranscriptionOutcomeEnum`, `AudioSegmentDiagnostic`.
- `tools/moonshine_service/engine.py`: `MoonshineEngine` (loads `Transcriber` once in `lifespan`, closes on shutdown; validates 16 kHz mono 16-bit PCM WAV; runs `transcribe_without_streaming`).
- `tools/moonshine_service/app.py`: FastAPI app with `GET /health`, `GET /ready`, and `POST /transcribe`.
- `tools/moonshine_service/.env.example`
- `tools/moonshine_service/requirements.txt`

## 4. Upload Format & Request/Response Examples
- **Accepted Upload**: `multipart/form-data` with `file` containing a **16 kHz, mono (1 channel), 16-bit PCM WAV** (`<= 10 MB`, `<= 120.0s`).
- **Optional Header**: `X-Request-Id` (generated if omitted); `Authorization: Bearer <MOONSHINE_SERVICE_TOKEN>` if token is configured.
- **Success Response (`200 OK`)**:
```json
{
  "request_id": "abc123",
  "text": "Schedule a walk tomorrow morning.",
  "outcome": "success",
  "language": "en",
  "audio_duration_seconds": 2.4,
  "segments": [
    {
      "start_seconds": 0.12,
      "end_seconds": 2.35,
      "text": "Schedule a walk tomorrow morning."
    }
  ]
}
```
- **No Speech Response (`200 OK`)**: `text: ""`, `outcome: "no_speech"`, `segments: null`.

## 5. Queue, Timeout & Error Behavior
- Inference is serialized with `asyncio.Lock` off the event loop (`run_in_executor`), with bounded admission (`MAX_WAITING_REQUESTS = 4`).
- `503 SPEECH_PROVIDER_UNAVAILABLE`: Model not loaded/ready.
- `503 SPEECH_PROVIDER_BUSY`: Waiting queue full.
- `413 AUDIO_TOO_LARGE`: Upload exceeds 10 MB.
- `422 AUDIO_CORRUPT` / `AUDIO_EMPTY` / `UNSUPPORTED_AUDIO_FORMAT` / `AUDIO_DURATION_EXCEEDED`: Invalid WAV or format mismatch.
- `504 SPEECH_PROVIDER_TIMEOUT`: Inference exceeds 30s.
- `500 SPEECH_PROVIDER_ERROR`: Unexpected internal error.

## 6. Executed Checks & Remaining Limitations
- **Executed**:
  - Verified `.local-ai/stt-venv` (`Python 3.12.16`, `moonshine-voice==0.1.6`, `fastapi==0.165.0`, `uvicorn==0.54.0`, `python-multipart==0.0.34`).
  - Verified `lifespan(app)` loads `ModelArch.MEDIUM_STREAMING` from `.local-ai/models/stt/moonshine/.../quantized_26_11_02`.
  - Verified `/health` (`200`), `/ready` (`200`), 0.5s 16 kHz mono silence (`outcome: "no_speech"`), and invalid WAV (`AUDIO_CORRUPT`).
- **Remaining / Pending**:
  - Live `uvicorn` HTTP round-trip with a real spoken English WAV file (not executed because `httpx2` is not in `stt-venv` and no spoken WAV fixture was present).
  - Phase 8A.3 backend integration (`VoiceTranscriptionService` -> `http://127.0.0.1:8178/transcribe`).

## 7. Start, Readiness & Stop Commands
- **Start** (from repository root):
  ```bash
  .local-ai/stt-venv/bin/python -m uvicorn moonshine_service.app:app --app-dir tools --host 127.0.0.1 --port 8178 --workers 1
  ```
- **Readiness Check**:
  ```bash
  curl -s http://127.0.0.1:8178/ready
  ```
- **Stop**: Press `Ctrl+C` in the terminal running `uvicorn`.

## 8. Backend Integration Boundary for Phase 8A.3
- Backend `VoiceTranscriptionService` (`backend/app/ai/voice_service.py`) already normalizes uploads to 16 kHz mono 16-bit PCM WAV via `convert_to_wav16k` (`backend/app/ai/audio.py`).
- In Phase 8A.3, add a `MoonshineAdapter` (or HTTP client) that POSTs the normalized WAV to `http://127.0.0.1:8178/transcribe` and maps the JSON response directly to `TranscriptResult` (`backend/app/ai/schemas.py`).
