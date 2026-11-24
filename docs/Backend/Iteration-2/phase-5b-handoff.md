# Phase 5B Handoff: Grounded Speech Formatting & Browser Playback Controls (5B.1 – 5B.3)

**Phase Status:** Complete  
**Date:** 2026-11-24  
**Author:** Antigravity  
**Branch:** `backend-ai`  
**Prerequisites:** Phase 5A Handoff (`docs/Backend/Iteration-2/phase-5a-handoff.md`)  
**Follow-up Phase:** Phase 5C (Speech Output Reliability, Lifecycle, and Resource Evaluation)

---

## 1. Executive Summary

Phase 5B completes the end-to-end integration between validated assistant responses and user-controlled browser speech playback:
1. **Phase 5B.1 (Grounded Response-to-Speech Formatting):** Implemented a deterministic, zero-LLM formatter (`backend/app/ai/speech_formatter.py`) converting validated domain outcomes into concise, speakable text tied to response identity. Ensures pending proposals always state *"ready for review"* and *"has not been saved"*, while committed actions describe the exact committed domain operation.
2. **Phase 5B.2 (Browser Synthesis Client & Playback Controls):** Implemented typed binary audio synthesis client methods and an accessible playback toolbar (`useSpeechPlayer.ts`, `SpeechPlaybackControls.tsx`) offering Play, Stop, Replay, and Mute controls with in-memory caching, microphone mutual exclusion, and supersession protection.
3. **Phase 5B.3 (Integration Verification & Closure):** Validated error isolation (speech synthesis errors do not alter domain state or prompt re-mutation), verified cleanup on unmount/household switch/recording, confirmed verified Kokoro startup instructions, and authored this consolidated Phase 5B handoff.

---

## 2. Architecture & Data Flow

```mermaid
flowchart TD
    subgraph Backend["Main Backend (Python 3.14)"]
        VAL["ProposalValidationService / WorkflowService\n(Validated Domain State)"]
        FMT["SpeechFormatter\n(Grounded Factual Formatting)"]
        RESP["Assistant Response\n+ Optional SpeechMetadata"]
        TTS["POST /api/v1/.../synthesize-speech\n(Auth + CSRF + KokoroAdapter)"]

        VAL --> FMT
        FMT --> RESP
    end

    subgraph Frontend["BreatheWise Web App (React 19)"]
        UI["TypedAssistantSection\n(Response Card / Banner)"]
        CTRL["SpeechPlaybackControls\n(Play / Stop / Replay / Mute)"]
        HOOK["useSpeechPlayer\n(Audio Lifecycle & Memory Buffer)"]
        API["synthesizeSpeech(payload)\n(Binary Blob Fetch)"]

        RESP --> UI
        UI --> CTRL
        CTRL --> HOOK
        HOOK -->|"Explicit Play Click"| API
    end

    subgraph Service["Private Kokoro Service (Python 3.12, 127.0.0.1:7861)"]
        KOK["POST /synthesize\nKPipeline('a') on CPU -> 24kHz WAV"]
    end

    API -->|"Authenticated HTTP POST"| TTS
    TTS -->|"Loopback HTTP POST"| KOK
    KOK -->|"Mono 16-bit WAV"| TTS
    TTS -->|"audio/wav Stream"| API
    API -->|"Object URL"| HOOK
```

---

## 3. Implemented Components

### 3.1. Grounded Speech Formatter (`backend/app/ai/speech_formatter.py`)
- **Factual Rules:**
  - *Pending Proposals:* Always state `"ready for your review"` and `"has not been saved"`. Never state or imply that an activity was created, updated, or completed.
  - *Committed Outcomes:* Only state actual committed operations (e.g. `"Saved. Running has been created."`, `"Saved. Progress on Yoga has been recorded."`).
  - *Replayed Outcomes:* Explain that the proposal was already applied and show the existing result.
  - *Rejections:* State `"The proposal was rejected and discarded. No activity changes were saved."`
  - *Clarifications & Queries:* Preserves exact clarification questions and read-only query summary counts.
- **Speakable Values:** Explicit 12-hour AM/PM format in user's timezone (`format_speakable_time`), unambiguous dates (`format_speakable_date`), correct unit plurals (`format_quantity`), and safe word-boundary truncation under 500 characters (`truncate_safely`).
- **Safety & Isolation:** Faults during formatting fall back gracefully to `speech=None` without failing database transactions or visible responses. Excludes internal IDs, database versions, and sensitive properties.

### 3.2. Schemas & Contracts
- **Backend Schema (`backend/app/ai/schemas.py`):**
  Added optional `speech: SpeechMetadata | None = None` to all assistant responses and outcome schemas:
  ```python
  class SpeechMetadata(BaseModel):
      text: str = Field(..., max_length=500)
      voice: str = Field(default="af_heart")
      speed: float = Field(default=1.0, ge=0.8, le=1.2)
      response_kind: str
      reference_id: str | None = None
  ```
- **Frontend Contract (`frontend/src/api/assistant.ts`):**
  - Added `SpeechMetadata` TypeScript interface.
  - Added `synthesizeSpeech(householdId, payload, signal)` calling `POST .../assistant/synthesize-speech` with `responseType: 'blob'`.

### 3.3. Browser Playback Hook (`frontend/src/features/planner/voice/useSpeechPlayer.ts`)
- **Lifecycle States:** `idle`, `generating`, `playing`, `stopped`, `muted`, `error`.
- **In-Memory Replay Cache:** Stores generated audio object URLs in-memory per response identity; repeated clicks on `Play` replay instantly without network or GPU/CPU synthesis overhead.
- **Supersession & Cleanup:** Replaced responses abort pending synthesis fetches and revoke prior object URLs (`URL.revokeObjectURL`).
- **Microphone Coordination:** When recording starts, audio playback immediately pauses and pending synthesis generation is aborted. Audio completing synthesis during capture does not play.
- **Mute Controls:** Halts playing audio and prevents queued synthesis from playing until unmuted.

### 3.4. UI Controls (`frontend/src/features/planner/voice/SpeechPlaybackControls.tsx` & `.css`)
- Accessible controls embedded inside proposal cards, clarification cards, query cards, no-action cards, error cards, and apply/reject result banners.
- Includes Play/Stop toggle button with loading spinner, secondary Stop button, Mute/Unmute toggle, dynamic status announcement pill, and dismissible error banner.

---

## 4. Exact Kokoro Service Startup Runbook

### Working Directory: `BreatheWise/.local-ai` (Preferred)
```bash
cd /Users/herilvyas/Desktop/BreatheWise/.local-ai

# Set Hugging Face cache to the existing local cache directory:
export HF_HOME="$PWD/cache/huggingface"

# (Optional) If KOKORO_SERVICE_TOKEN is set in backend/.env:
# read -s "KOKORO_SERVICE_TOKEN?Enter Kokoro Service Token: " && export KOKORO_SERVICE_TOKEN

# Start the service on 127.0.0.1:7861 with 1 worker:
./kvenv/bin/python -m uvicorn kokoro_service.app:app --app-dir ../tools --host 127.0.0.1 --port 7861 --workers 1
```

### Alternative: From Project Root (`BreatheWise/`)
```bash
cd /Users/herilvyas/Desktop/BreatheWise
export PYTHONPATH=tools
export HF_HOME="$PWD/.local-ai/cache/huggingface"
.local-ai/kvenv/bin/python -m uvicorn kokoro_service.app:app --host 127.0.0.1 --port 7861 --workers 1
```

### Health & Readiness Check (without `jq`)
```bash
curl -s http://127.0.0.1:7861/health
# Expected Output:
# {"status":"ready","model":"Kokoro-82M","device":"cpu","pipeline_loaded":true,"sample_rate":24000,"allowed_voices":["af_heart"]}
```

### Stopping the Service
Press `Ctrl+C` in the terminal, or terminate via port:
```bash
kill $(lsof -t -i :7861)
```

---

## 5. Verification Evidence & Checks Run

1. **Speech Formatter & Kokoro Backend Test Suite:**
   ```bash
   $ PYTHONPATH=backend backend/.venv/bin/pytest backend/tests/test_speech_formatter.py backend/tests/test_kokoro_tts.py -vv
   ======================== 16 passed, 1 warning in 0.29s =========================
   ```
   - Covers: sanitization, word-boundary truncation under 500 chars, explicit AM/PM in user timezone, pluralization, proposal vs apply vs replay wording, progress vs completion, clarification questions, query counts, and mutation safety.
2. **Frontend Type Check & Production Build:**
   ```bash
   $ npm --prefix frontend run build
   vite v8.3.8 building client environment for production...
   ✓ built in 91ms (zero errors)
   ```
3. **Frontend Linter:**
   ```bash
   $ npm --prefix frontend run lint
   Finished in 44ms on 31 files with 0 errors.
   ```

---

## 6. What Was NOT Done (Phase Boundaries Maintained)

- **Phase 5C Deferred:** Reliability stress tests, multi-turn resource benchmarking, and expanded timeout/recovery matrix.
- **Phase 6 Deferred:** Continuous conversation sessions, automatic conversational turn taking, hands-free listening, and speech interruption/barge-in.
- **Safety Boundary:** All playback is user-initiated (explicit `Play` click); speech synthesis is completely decoupled from domain write authorizations.
