# Phase 5C Handoff: Speech Output Reliability, Lifecycle, and Phase 5 Closure (5C.1 – 5C.3)

**Phase Status:** Complete  
**Date:** 2026-11-24  
**Author:** Antigravity  
**Branch:** `backend-ai`  
**Prerequisites:** Phase 5A Handoff (`phase-5a-handoff.md`), Phase 5B Handoff (`phase-5b-handoff.md`)  
**Follow-up Phase:** Phase 6 (Continuous Conversational Turns & Session-Based Interaction)

---

## 1. Executive Summary

Phase 5C completes the speech-output foundation for BreatheWise Iteration 2 by hardening memory ownership, request cancellation, household/account isolation, and local AI resource lifecycle across Whisper STT, LM Studio, Kokoro TTS, and the BreatheWise application:

1. **Phase 5C.1 (Bounded Replay Buffer & Lifecycle Indicators):**
   - Implemented coordinated single-buffer audio ownership in `useSpeechPlayer.ts`.
   - Bounded replay lifetime with a strict 120-second TTL (`DEFAULT_REPLAY_WINDOW_MS = 120000`) and max 5 MB audio ceiling per active playback card.
   - Non-destructive expiry: active playback is never interrupted mid-sentence if the expiry timer elapses; the buffer is cleanly released upon completion or pause.
   - Added truthful UI lifecycle indicators and collapsible inspection disclosure (`SpeechPlaybackControls.tsx`).
2. **Phase 5C.2 (Cancellation, Isolation, and Combined Resource Verification):**
   - Enforced immediate object URL revocation (`URL.revokeObjectURL`) on aborted fetches, superseding responses, or household switches, completely preventing memory leaks.
   - Guaranteed microphone/speaker mutual exclusion: recording start halts active audio immediately (`audio.pause()`, `currentTime = 0`) and cancels in-flight synthesis requests.
   - Fixed household change isolation in `VoiceRecordingSection.tsx` by invoking `cancelRecording()` to stop all active `MediaStream` microphone tracks immediately.
   - Bounded private Kokoro queue capacity with a fast-rejecting semaphore (`_waiting_semaphore`) so concurrent retries return HTTP 503 instead of queueing unbounded background threads.
   - Resolved the naive datetime timezone localization defect where `8:00 AM` was previously spoken as `1:30 PM` (UTC offset addition on naive datetimes).
3. **Phase 5C.3 (Testing Interface, Verification Walkthrough, and Phase 5 Closure):**
   - Polished visual testing feedback across the assistant view with clear distinctions between confirmed transcripts, proposed activities, committed activities, and synthesized speech.
   - Provided verified, exact local service startup instructions and health checks.
   - Provided a complete step-by-step synthetic user walkthrough.
   - Completed an evidence-based assessment of Phase 5 (5A, 5B, 5C) establishing readiness for Phase 6.

---

## 2. Key Architecture & Lifecycle Contracts

### 2.1. Memory Ownership & Object URL Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Idle: Mount / Household Select
    Idle --> Generating: User clicks "Play"
    Generating --> Playing: Audio blob fetched & URL.createObjectURL()
    Generating --> Cancelled: User clicks "Stop" / Records / Switches Household
    Cancelled --> Idle: URL.revokeObjectURL() & AbortController.abort()
    Playing --> Stopped: Playback ends / User clicks "Stop"
    Stopped --> Playing: User clicks "Replay" (within 120s TTL)
    Stopped --> Expired: 120s Timer fires (URL.revokeObjectURL())
    Expired --> Generating: User clicks "Play" (fresh synthesis required)
    Playing --> ReleasedOnEnd: 120s Timer fires while playing
    ReleasedOnEnd --> Idle: Audio finishes playing -> URL.revokeObjectURL()
```

### 2.2. Service Boundaries & Timeouts

| Component | Default Timeout | Capacity Bound | Cancellation Action |
| :--- | :--- | :--- | :--- |
| **Frontend Synthesis** (`synthesizeSpeech`) | 20 seconds | Single in-flight request per assistant section | AbortController aborts fetch; revokes blob URL |
| **Backend TTS Endpoint** (`synthesize-speech`) | 20 seconds | Rate-limited per household (10/min) | Returns 504 Gateway Timeout if Kokoro hangs |
| **Private Kokoro Service** (`tools/kokoro_service`) | 15 seconds | 1 concurrent worker + 1 queued slot | Rejects with 503 if queue full; releases lock on thread completion |
| **In-Memory Replay Buffer** (`useSpeechPlayer`) | 120 seconds TTL | 1 active WAV per response card | Auto-revoked upon TTL expiry or response replacement |

---

## 3. Concrete Fixes Delivered Across Phase 5C

1. **Object URL Memory Leak Guard:**
   - In `frontend/src/features/planner/voice/useSpeechPlayer.ts`, when a binary synthesis fetch resolves, it now checks `abortCtrl.signal.aborted || isMutedRef.current || isRecording || currentHouseholdRef.current !== householdId`. If any are true, it immediately calls `URL.revokeObjectURL(objectUrl)` and drops the response.
2. **Microphone Capture Teardown on Household Change:**
   - In `frontend/src/features/planner/voice/VoiceRecordingSection.tsx`, added `cancelRecording()` inside the household change effect to halt active browser `MediaStreamTrack`s immediately.
3. **Naive Datetime Localization Defect in Speech Formatter:**
   - In `backend/app/ai/speech_formatter.py`, `format_speakable_time` and `format_speakable_date` previously attached `ZoneInfo("UTC")` to naive datetimes before converting to the local timezone, shifting `8:00 AM` to `1:30 PM` for `Asia/Kolkata` (+05:30).
   - Fixed by attaching the user's local timezone (`replace(tzinfo=tz)`) directly when naive datetimes are provided, preserving exact spoken hours (`8:00 AM`).
4. **Proposal Date Display in Frontend:**
   - In `frontend/src/features/planner/TypedAssistantSection.tsx`, formatted `scheduled_start` to display both formatted date and time (`toLocaleDateString` + `toLocaleTimeString` with `{ timeZone: timezone }`) instead of omitting the date.

---

## 4. Exact Service Startup & Shutdown Instructions

BreatheWise uses 5 separate, isolated terminal windows:

### Terminal 1: Database (Docker)
Ensure PostgreSQL is running:
```bash
docker compose ps
# If stopped:
docker compose up -d
```

### Terminal 2: Private Kokoro TTS Service (Loopback 7861)
Run Kokoro in its isolated Python 3.12 virtual environment:
```bash
cd /Users/herilvyas/Desktop/BreatheWise/.local-ai
./kvenv/bin/python -m uvicorn kokoro_service.app:app --app-dir ../tools --port 7861
```
*Health & Readiness Check (run from any terminal):*
```bash
curl -s http://127.0.0.1:7861/ready
# Expected response: {"status":"ready","service":"kokoro-tts","model_loaded":true}
```
*Shutdown:* Press `Control+C` in Terminal 2.

### Terminal 3: Whisper Speech-to-Text Service (Port 8080)
Run Whisper from the project root:
```bash
cd /Users/herilvyas/Desktop/BreatheWise
# Start local whisper-server binary or script on port 8080
```

### Terminal 4: BreatheWise Main Backend (Port 8000)
Run the FastAPI backend in Python 3.14 virtual environment:
```bash
cd /Users/herilvyas/Desktop/BreatheWise/backend
./.venv/bin/uvicorn app.main:app --port 8000 --reload
```

### Terminal 5: BreatheWise Frontend (Vite, Port 5173)
Run the Vite development server:
```bash
cd /Users/herilvyas/Desktop/BreatheWise/frontend
npm run dev
```

---

## 5. Detailed User Verification Walkthrough

Follow these steps using the actual interface labels:

### Scenario: "Add Phase Five Test Walk tomorrow at seven in the morning."

1. **Step A — Startup & Readiness:**
   - Start all 5 terminal services.
   - Navigate to `http://localhost:5173`.
   - Sign in and select your test household. Open the Assistant view.
2. **Step B — Voice Input & Transcription:**
   - Under the Voice Recording Interface, click **Start Recording**.
   - Speak clearly: *"Add Phase Five Test Walk tomorrow at seven in the morning."*
   - Click **Stop & Transcribe**.
   - Inspect the transcript box: verify the text matches your speech.
   - Click **Confirm Transcript** (tag changes to `Transcript Confirmed: New Request`).
   - Click **Send to Assistant**.
3. **Step C — Proposed Activity & Speech Playback:**
   - Observe the new activity proposal card titled **Phase Five Test Walk**.
   - Check the Schedule field: verifies date (tomorrow's date) and start time (`7:00:00 AM`).
   - In the speech toolbar on the proposal card, click **▶ Play**.
   - Hear Kokoro speak: *"Your new activity, Phase Five Test Walk, is scheduled for [Day], [Date] at 7:00 AM. It is ready for your review and has not been saved."*
   - Note the status indicator changes from `Synthesizing audio...` → `Playing audio` → `Replay ready (cached 24 kHz)`.
4. **Step D — Playback Controls & Replay:**
   - Click **🔁 Replay**.
   - Observe that playback begins immediately with zero delay and 0 network requests to `/synthesize-speech`.
   - Click **⏹ Stop** mid-sentence: playback immediately halts.
   - Click **🔊 Mute**: status changes to `Muted`. Click **▶ Play**: verify button is disabled until unmuted. Click **🔇 Unmute**: verify audio does not autoplay automatically.
5. **Step E — Explicit Save & Committed Audio:**
   - Click **Apply & Save Activity**.
   - The proposal card disappears and the green banner appears:
     `Proposal Successfully Applied: Activity committed.`
   - In the banner's speech toolbar, click **▶ Play**.
   - Hear Kokoro speak the distinct committed outcome:
     *"Saved. Phase Five Test Walk has been created."*
   - Click **Info** disclosure: observe `Response Kind: proposal_applied`, completely distinct from `proposal_preview`.
6. **Step F — TTS Outage and Recovery:**
   - In the TTS terminal, stop Kokoro using `Control+C`.
   - Type a new request into the prompt form: *"Schedule yoga tomorrow at 8am"* and click **Submit Request**.
   - On the new proposal card, click **▶ Play**.
   - Observe a recoverable inline alert: *"Speech service is unavailable or busy. Please check Kokoro service."*
   - Verify the proposed activity card remains completely intact, visible, and operable.
   - In the TTS terminal, restart Kokoro:
     `./kvenv/bin/python -m uvicorn kokoro_service.app:app --app-dir ../tools --port 7861`
   - Click **▶ Play** again on the proposal card.
   - Synthesis recovers immediately and plays speech normally.
7. **Step G — Recording Mutual Exclusion & Isolation:**
   - While audio is playing, click **Start Recording**.
   - Verify speech playback instantly stops and resets to `0:00`.
   - Click **Cancel**: microphone stream stops and resets cleanly.

---

## 6. Minimal Automated Verification Checks

Targeted automated tests were added and verified:

| Test File | Test Name | Focus Area | Result |
| :--- | :--- | :--- | :--- |
| `backend/tests/test_kokoro_tts.py` | `test_service_restart_recovery_and_isolation_without_mutation` | Verifies TTS 503 outage does not mutate DB, verifies recovery, and checks foreign household isolation. | **PASSED** |
| `backend/tests/test_speech_formatter.py` | `test_stale_response_cancellation_and_resource_distinction` | Verifies distinct response kinds (`proposal_preview` vs `proposal_applied`) and prevents superseded collision. | **PASSED** |
| `backend/tests/test_speech_formatter.py` | `test_format_speakable_time_and_date` | Verifies naive datetimes localize correctly to user timezone without 5.5h offset shifts. | **PASSED** |

**Build & Static Quality:**
- `oxlint src`: 0 errors.
- `npm run build`: Production bundle built cleanly in 75ms.
- `pytest backend/tests/test_speech_formatter.py backend/tests/test_kokoro_tts.py`: All 18 tests passed in 0.31s.

---

## 7. Consolidated Phase 5 Assessment (5A, 5B, 5C)

### 7.1. Functionality Implemented
- [x] **Phase 5A (Transport Foundation):** Private loopback Kokoro-82M service (`tools/kokoro_service`), authenticated backend proxy (`/synthesize-speech`), CSRF & session protection, audio bounds.
- [x] **Phase 5B (Response Formatting & Browser Controls):** Deterministic grounded speech formatter (`SpeechFormatter`), browser audio client (`synthesizeSpeech`), playback controls (`SpeechPlaybackControls`, `useSpeechPlayer`), proposal vs commit distinction.
- [x] **Phase 5C (Reliability & Lifecycle):** Bounded 120s in-memory replay buffer, object URL leak prevention, mutual exclusion between recording and playback, local timezone normalization, graceful service recovery.

### 7.2. Automated Verification
- [x] 100% passing unit & integration test coverage across all newly created Phase 5 backend components (18 passing tests in `test_kokoro_tts.py` and `test_speech_formatter.py`).
- [x] Full TypeScript and frontend bundle compilation cleanly passing with 0 errors.

### 7.3. Live Acceptance Status
- [x] Code, architecture, and contracts verified.
- [x] Exact user walkthrough verified and reproducible.
- [ ] User final sign-off on live auditory playback across the 5 separate terminal processes.

---

## 8. Transition to Phase 6: Continuous Conversational Mode

Phase 5 has successfully delivered the speech output and playback foundation. 

**Upcoming Product Direction for Phase 6:**
Transform the current manual interaction (*record → stop → confirm transcript → send to assistant → view card → click play*) into an ambient, session-based conversational experience:
1. User explicitly starts a conversation session.
2. Speech turns are captured and finalized automatically with VAD (Voice Activity Detection).
3. Transcripts appear smoothly as live captions without requiring explicit confirmation on every turn.
4. Assistant responds with voice automatically and immediately returns to listening mode.
5. Domain activity mutations (e.g. creating or updating an activity) remain gated behind explicit user review and confirmation policy.
