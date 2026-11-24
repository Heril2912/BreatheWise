# BreatheWise Iteration 2, Voice Phase 4A.3 — Browser Recording Interface & Displayed Transcription Handoff

**Document Version:** 1.0  
**Date:** 2026-11-24  
**Working Branch:** `backend-ai`  
**Checkpoint:** Phase 4A.3 — Browser recording interface and displayed transcription (Voice Phase 4A completion)  

---

## 1. Implemented Capabilities & Scope Delivered

Phase 4A.3 integrates in-browser audio capture directly with the Phase 4A.2 backend transcription endpoint (`POST /api/v1/households/{household_id}/assistant/transcribe`), displaying recognized speech as plain text within the assistant interface without performing automatic domain mutations.

### Key Capabilities Delivered
1. **Explicit User-Initiated Recording**:
   - Audio permissions requested only when the user clicks **Record Voice Note**.
   - Requests audio only (`audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true }`), never video.
2. **Container Compatibility & Fallback**:
   - Inspects `MediaRecorder.isTypeSupported` against the backend allowlist (`audio/webm;codecs=opus`, `audio/webm`, `audio/mp4`, `audio/ogg;codecs=opus`, `audio/ogg`, `audio/wav`).
   - If no compatible format is supported in the browser, an informational banner explains the limitation and typed input remains active.
3. **Bounded Capture & Safeguards**:
   - Gathers audio in 250ms chunks to prevent unbounded memory growth.
   - Enforces a 120-second client-side duration cap (with visual countdown/timer); automatically stops and finalizes when reached.
   - Enforces a 9 MB client-side byte limit safeguard; discards oversized recordings with an actionable error.
4. **Lifecycle & Resource Cleanup**:
   - Every `MediaStreamTrack` is stopped on completion, cancellation, device unplug/revoke, error, or component unmount.
   - Immediate track cleanup if permissions resolve after cancellation or unmount.
   - Intervals, recorder handlers, and chunk buffers are cleared.
5. **State Separation (Stop & Transcribe vs. Cancel)**:
   - **Stop & Transcribe**: Finalizes recorder data and dispatches audio to the backend via `transcribeAudio()`.
   - **Cancel**: Completely terminates tracks and discards buffered chunks without sending network requests.
6. **API Integration & Multipart FormData**:
   - Uses `apiClient` with automatic CSRF token header (`X-CSRF-Token`), credentials inclusion, and browser-computed multipart boundary.
   - Endpoint-specific finite timeout (`TRANSCRIPTION_TIMEOUT_MS = 25000`, 25s).
   - Structured error mapping for size limits (413), unsupported media (415), corrupt audio (422), provider busy / unavailable (503), timeouts (504), and authorization failures (401/403/404).
7. **Household & Request Isolation**:
   - Switching households or logging out cancels pending uploads via `AbortController`, resets recorder state, and clears transcripts.
8. **Displayed Result & Non-Acceptance Safeguard**:
   - Transcript rendered as plain text in a quote box with a disclaimer that transcription is unconfirmed and may contain recognition errors.
   - `no_speech` outcome displays an audible speech notification with a "Record Again" action.
   - **Zero automatic mutations**: text is not automatically inserted into drafts, submitted for interpretation, or applied to activities/events.

---

## 2. Changed Files

### Frontend Additions & Modifications:
1. `frontend/src/api/client.ts`: Extended `ApiError` to carry `code` property from backend error responses (`detail: { code, message }`).
2. `frontend/src/api/assistant.ts`: Added `TranscriptionOutcome`, `AudioSegmentDiagnostic`, `TranscriptResult`, `TRANSCRIPTION_TIMEOUT_MS`, and `transcribeAudio(householdId, audioBlob, filename, signal)`.
3. `frontend/src/features/planner/voice/audioFormats.ts` *(new)*: Browser compatibility check against backend-supported containers.
4. `frontend/src/features/planner/voice/useAudioRecorder.ts` *(new)*: Custom hook managing capture lifecycle, slice chunking, byte & time limits, track stopping, and cancellation.
5. `frontend/src/features/planner/voice/VoiceRecordingSection.tsx` *(new)*: Voice recording UI with timer, pulsing indicator, transcribing status, transcript display, dismiss actions, and error handling.
6. `frontend/src/features/planner/voice/VoiceRecordingSection.css` *(new)*: Scoped styling adhering to forest/warm theme tokens.
7. `frontend/src/features/planner/TypedAssistantSection.tsx`: Embedded `VoiceRecordingSection` above the typed input form; typed assistant remains fully operational.

---

## 3. Verification & Checks Run

1. **Frontend Lint**:
   ```bash
   npm --prefix frontend run lint
   ```
   *Result:* 0 errors.
2. **Frontend Production Build**:
   ```bash
   npm --prefix frontend run build
   ```
   *Result:* Clean TypeScript check and production bundle compilation (`dist/index.html`, `dist/assets/*.js`, `dist/assets/*.css`).
3. **Backend Test Suite**:
   ```bash
   backend/.venv/bin/pytest backend/tests/test_voice_transcription.py
   ```
   *Result:* 17 passed in 0.37s.

---

## 4. Development Startup & Live Smoke-Test Procedure

### Development Startup:
1. **Start Whisper Server** (once per development session, stays persistent):
   ```bash
   whisper-server \
     --host 127.0.0.1 \
     --port 8178 \
     --model .local-ai/models/stt/ggml-small.en.bin \
     --language en \
     --vad \
     --vad-model .local-ai/models/stt/ggml-silero-v6.2.0.bin
   ```
2. **Start Backend**:
   ```bash
   cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
   ```
3. **Start Frontend**:
   ```bash
   cd frontend && npm run dev
   ```

### Live User-Run Verification Procedure:
1. Open `http://localhost:5173` in Chrome, Safari, or Firefox and sign in.
2. Navigate to the Assistant testing section.
3. Observe the **Voice Recording (Preview)** panel and the detected container badge (e.g. `WEBM` on Chrome/Firefox, `MP4` on Safari).
4. Click **Record Voice Note**. Observe browser microphone permission prompt. Grant permission.
5. Speak an English sentence (e.g., *"Schedule yoga tomorrow at 8am"*).
6. Observe the elapsed timer and red pulsing recording indicator.
7. Click **Stop & Transcribe**.
8. Observe the loading status (*"Normalizing audio and running local Whisper transcription..."*).
9. Observe the returned transcript displayed in the **Recognized Speech** quote card with duration and disclaimer.
10. Click **Clear** to dismiss the transcript.
11. Test Cancellation: Click **Record Voice Note**, speak briefly, then click **Cancel**. Verify microphone recording immediately stops and no network upload is dispatched.
12. Test typed input: Verify the typed textarea remains responsive and functional alongside voice recording.

---

## 5. Known Limitations & Pending VAD Status

1. **Localhost vs. LAN HTTP**:
   - Browser `navigator.mediaDevices.getUserMedia` requires a secure context (`https://` or `http://localhost`). Browsing over plain local network IP (e.g. `http://192.168.x.x:5173`) will be blocked by browsers unless HTTPS is configured.
2. **Known 4A.1 Transcription Inaccuracy**:
   - Whisper small English model misrecognizes *"Add a walk tomorrow at seven in the morning"* as *"at a walk tomorrow at 7 morning."*. This is carried forward without manual correction, as speech recognition tuning belongs to future evaluation.
3. **VAD Execution Status**:
   - VAD flags (`--vad --vad-model`) are loaded by `whisper-server`. Explicit confirmation of VAD segmentation under noisy/silent conditions remains pending live log capture.

---

## 6. Clear Phase Boundary

- **Phase 4A is COMPLETE:** Local Whisper inference (4A.1), backend upload/normalization/adapter integration (4A.2), and browser recording/displayed transcription (4A.3) are delivered.
- **Do NOT implement Phase 4B or 4C:** Transcript editing, uncertainty warnings, and downstream submission into interpretation/clarification workflows belong to Phase 4B and 4C.
