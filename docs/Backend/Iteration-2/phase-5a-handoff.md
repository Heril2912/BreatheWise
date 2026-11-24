# Phase 5A Handoff: Text-to-Speech Transport Foundation (5A.1 – 5A.3)

**Phase Status:** Complete  
**Date:** 2026-11-24  
**Author:** Antigravity  
**Branch:** `backend-ai`  
**Prerequisites:** Phase 4C Voice Intake Handoff (`docs/Backend/Iteration-2/phase-4c-handoff.md`)  
**Follow-up Phase:** Phase 5B (Response Content Formatting, Client Hook, Audio Player UI)

---

## 1. Executive Summary

Phase 5A establishes the speech synthesis transport foundation for BreatheWise:
1. **Phase 5A.1 (Technology Inventory & Environment Verification):** Verified the dedicated Kokoro virtual environment (`.local-ai/kvenv`, Python 3.12.16) and existing model assets (`hexgrad/Kokoro-82M`) without polluting the main backend Python 3.14 runtime.
2. **Phase 5A.2 (Private Persistent Kokoro Service):** Implemented an isolated, loopback-only FastAPI service (`tools/kokoro_service/`) with a single model pipeline lifecycle (`KPipeline(lang_code='a')`), single-in-flight concurrency control, warm-up probe, and memory-only WAV generation.
3. **Phase 5A.3 (Authenticated Backend Adapter Integration):** Integrated the main BreatheWise backend with the private Kokoro service through `KokoroAdapter`, exposing an authenticated, CSRF-guarded, household-scoped synthesis endpoint `POST /api/v1/households/{household_id}/assistant/synthesize-speech` returning mono 16-bit PCM WAV at 24 kHz with `Cache-Control: no-store`.

---

## 2. Architecture & Service Boundaries

```mermaid
flowchart LR
    subgraph Client["Frontend / Client"]
        B[BreatheWise Web App]
    end

    subgraph Backend["Main BreatheWise Backend (Python 3.14)"]
        R["POST .../assistant/synthesize-speech\n(Auth + CSRF + Household Check)"]
        A["KokoroAdapter\n(Loopback Validation + Concurrency Semaphore)"]
        R --> A
    end

    subgraph Service["Private Kokoro Service (Python 3.12, Loopback Only)"]
        E["POST /synthesize\n(Bearer Token + Concurrency Gate)"]
        K["KPipeline('a') on CPU\naf_heart, 24kHz"]
        E --> K
    end

    B -->|"Authenticated HTTP POST (Bounded Text)"| R
    A -->|"HTTP POST (Private Network / Loopback)"| E
```

### Environment Isolation
- **Main Backend:** Python 3.14 virtualenv (`backend/.venv`), PyTorch/Kokoro free.
- **Kokoro Service:** Python 3.12 virtualenv (`.local-ai/kvenv`), Kokoro 0.9.4, PyTorch 2.15.0, soundfile 0.14.0, espeak-ng 1.52.0.
- **Weights & Cache:** Stored in `.local-ai/cache/huggingface` (reused; no duplicated downloads or runtime fetch).

---

## 3. Implemented Components

### 3.1. Private Kokoro Service (`tools/kokoro_service/`)
- `tools/kokoro_service/config.py`: Validates service configuration (`KOKORO_HOST`, `KOKORO_PORT=7861`, `KOKORO_SERVICE_TOKEN`, `HF_HOME`, `KOKORO_ALLOWED_VOICES={"af_heart"}`).
- `tools/kokoro_service/schemas.py`: Pydantic models for `/synthesize` input (`text`, `voice`, `speed`) and `/health` output.
- `tools/kokoro_service/engine.py`: Single `KPipeline` instance initialized during lifespan, warms up on startup, synthesizes speech to memory buffer, outputs 24,000 Hz 16-bit mono PCM WAV.
- `tools/kokoro_service/app.py`: FastAPI application with `/health` and `POST /synthesize`, bearer authentication, and concurrency rejection (`503` when busy).
- `tools/kokoro_service/requirements.txt` & `.env.example`: Reproducible setup and sanitized configuration template.

### 3.2. Main Backend Kokoro Adapter (`backend/app/ai/kokoro_adapter.py`)
- `KokoroAdapter`:
  - Validates `KOKORO_BASE_URL` to ensure strictly loopback (`127.0.0.1`, `localhost`, `::1`).
  - Manages persistent async `httpx.AsyncClient` with connection pooling and timeouts (connect: 5s, read: 30s).
  - Outgoing concurrency semaphore (`settings.KOKORO_MAX_CONCURRENT_REQUESTS`).
  - Safe error translation into domain exceptions (`TTSProviderDisabledError`, `TTSProviderUnavailableError`, `TTSProviderTimeoutError`, `TTSProviderBusyError`, `TTSProviderResponseError`).
  - Validates WAV header and byte boundaries (`MAX_AUDIO_BYTES = 5 MB`).

### 3.3. HTTP API Endpoint (`backend/app/ai/router.py`)
- **Route:** `POST /api/v1/households/{household_id}/assistant/synthesize-speech`
- **Security:**
  - Session authentication (`bw_session` cookie).
  - CSRF check (`verify_csrf`).
  - Household active membership verification (`ActivityService.verify_active_membership`).
- **Request Payload:**
  ```json
  {
    "text": "Your walk is ready for review.",
    "voice": "af_heart",
    "speed": 1.0
  }
  ```
  - `text`: 1 to 500 characters, whitespace normalized.
  - `voice`: `af_heart` (allowlisted).
  - `speed`: 0.8 to 1.2 (default 1.0).
- **Response:**
  - Status `200 OK`
  - `Content-Type: audio/wav`
  - `Cache-Control: no-store, no-cache, must-revalidate, private`
  - `X-Request-Id: bw-tts-...`
  - `X-Audio-Duration: 2.50`
  - `X-Sample-Rate: 24000`
- **Error Mapping:**
  - `400 Bad Request`: Invalid parameters or unsupported voice.
  - `401 Unauthorized`: Unauthenticated session.
  - `403 Forbidden`: Invalid CSRF or inactive household membership.
  - `422 Unprocessable Content`: Schema validation error.
  - `502 Bad Gateway`: Upstream synthesis corrupt or returned invalid audio format.
  - `503 Service Unavailable`: Kokoro service disabled, down, or busy.
  - `504 Gateway Timeout`: Kokoro service read timeout.

---

## 4. Verification & Test Evidence

### 4.1. Unit and Integration Test Suite
```bash
$ PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/test_kokoro_tts.py -vv
========================= 7 passed, 1 warning in 0.26s =========================
```
- `test_validate_kokoro_base_url`: Verifies rejection of non-loopback URLs.
- `test_synthesize_speech_requires_auth`: 401 on unauthenticated calls.
- `test_synthesize_speech_requires_csrf`: 403 on missing or invalid CSRF.
- `test_synthesize_speech_enforces_household_membership`: 404/403 for non-members.
- `test_synthesize_speech_input_validation`: 422 on invalid length, speed out-of-range, disallowed voice.
- `test_synthesize_speech_success`: Complete synthesis flow, byte delivery, WAV header verification, and zero DB mutation assertion.
- `test_synthesize_speech_provider_errors`: Error mapping for disabled, offline, busy, and timeout conditions.

### 4.2. Regression Test Suite
```bash
$ PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/test_voice_transcription.py backend/tests/test_assistant_api.py -q
27 passed, 3 warnings in 0.69s
```

### 4.3. Service In-Memory Smoke Test
- Synthesized test sentence: `"Your walk is ready for review. It has not been saved."`
- Output: 3.62s audio, 24,000 Hz mono 16-bit PCM WAV (174,004 bytes).
- Cold start / warm synthesis latencies on Apple Silicon CPU: ~0.35s first call, ~0.14s subsequent calls.

---

## 5. Startup & Operational Runbook

### Starting the Kokoro Service (Development)
```bash
# In tools/kokoro_service directory or from project root:
export PYTHONPATH=tools
export HF_HOME=$(pwd)/.local-ai/cache/huggingface
export KOKORO_SERVICE_TOKEN=local-dev-kokoro-token
.local-ai/kvenv/bin/uvicorn kokoro_service.app:app --host 127.0.0.1 --port 7861
```

### Health Check
```bash
curl -s http://127.0.0.1:7861/health | jq .
# Expected: {"status":"ready","model":"Kokoro-82M","device":"cpu","pipeline_loaded":true,"sample_rate":24000,"allowed_voices":["af_heart"]}
```

### Main Backend Configuration (`backend/.env`)
```ini
KOKORO_ENABLED=true
KOKORO_BASE_URL=http://127.0.0.1:7861
KOKORO_SERVICE_TOKEN=local-dev-kokoro-token
KOKORO_TIMEOUT_SECONDS=15.0
KOKORO_MAX_TEXT_LENGTH=500
KOKORO_MAX_CONCURRENT_REQUESTS=1
```

---

## 6. What Was NOT Done (Boundaries Maintained)

- **Phase 5B Scope Deferred:** No frontend audio player, audio controls, automatic synthesis on interpretation, or response-to-speech text normalization (grounding rules).
- **Phase 6 Scope Deferred:** No continuous conversation mode, hands-free turn transitions, or caption-mode changes.
- **Safety Boundary:** The endpoint strictly outputs audio bytes. It does NOT create, save, approve, or mutate any activities or proposals.
