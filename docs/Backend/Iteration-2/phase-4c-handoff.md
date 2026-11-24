# BreatheWise Iteration 2, Voice Phase 4C — Consolidated Handoff: End-to-End Voice Integration, Clarification Routing, and Consolidated Testing

**Document Version:** 1.1  
**Date:** 2026-11-24  
**Working Branch:** `backend-ai`  
**Checkpoint:** Consolidated Phase 4C Completion (Subphases 4C.1, 4C.2, and 4C.3 + Runtime Hardening)

---

## 1. Executive Summary & Architecture

Phase 4C completes the end-to-end voice journey for BreatheWise Iteration 2. It integrates local browser audio recording and local Whisper speech-to-text with the existing typed assistant interpretation, clarification, and proposal approval workflows.

### Architectural Invariants Strictly Maintained:
1. **Three Distinct, Explicit User Actions:**
   - **Action 1 (Confirm Transcript):** Local in-memory wording review and correction. Never triggers backend interpretation, auto-completes actions, or mutates database state.
   - **Action 2 (Send Request / Send Answer):** Dispatches confirmed transcript into either the new request interpretation pipeline (`/assistant/interpret`) or clarification answer pipeline (`/assistant/clarifications/reply`).
   - **Action 3 (Save Proposal):** Explicit user approval to apply proposed activity mutations (`/assistant/proposals/{proposal_id}/apply`). Persisting mutations is **never** automatic; user confirmation of the proposal card is required.
2. **Reused Typed Pipeline:** Zero duplicate voice interpretation pipelines or alternative decision engines were introduced. Spoken text routes through the identical endpoints, rate limits, schema validations, and idempotent workflow revisions as typed input.
3. **Stale Target Protection:** Clarification answers snapshot active workflow and revision context at confirmation time. If the question changes or expires prior to sending, the action is invalidated to prevent misdirected answers.
4. **Resilient Failure Recovery:** Retry mechanisms for ambiguous timeouts, offline Whisper handling (HTTP 503 fallback to typed assistant), and same-proposal retry recovery for interrupted apply operations.

---

## 2. Changed Files & Implemented Contracts

### Frontend:
- `frontend/src/features/planner/voice/transcriptReviewModel.ts`:
  - Added `ReviewDestination` union (`new_request` vs `clarification`).
  - Added destination snapshotting to `confirmReview(current, destination)`.
  - Invalidation triggers: any draft text edit invalidates review status and destination.
- `frontend/src/features/planner/voice/VoiceRecordingSection.tsx`:
  - Added pending clarification banner: *"Answering Clarification: [Question]"*.
  - Dynamic action buttons: **"Send to Assistant"** (for new requests) vs **"Send Answer"** (for pending clarifications).
  - Stale target detection: compares confirmation destination against active clarification target.
  - Actionable warnings and disabled states on context mismatch.
- `frontend/src/features/planner/voice/VoiceRecordingSection.css`:
  - Scoped styling for `.voice-clarification-target-banner`, `.voice-dest-badge`, `.voice-dest-clarification`, and `.voice-dest-request`.
- `frontend/src/features/planner/TypedAssistantSection.tsx`:
  - Reusable submission pipelines: `submitAssistantText` and `submitClarificationReply`.
  - Added Consolidated Testing Stages guide: `1. Speak or Type → 2. Review Transcript (Confirm) → 3. Send Request / Send Answer → 4. Review Proposal → 5. Save Proposal → 6. Inspect Persistence`.
  - Added **"Show Testing IDs"** toggle revealing non-sensitive IDs: Household ID, Conversation ID, Focus Activity ID, Active Workflow ID, Revision, Proposal ID, and Clarification ID.
- `frontend/src/api/assistant.ts`:
  - Preserved strict types for `TranscriptResult`, `ClarificationReplyPayload`, `ProposalApplyResponse`, and `ConversationStateOut`.

### Backend:
- `backend/app/ai/audio.py`:
  - Enhanced `probe_audio` and `convert_to_wav16k` to handle streaming MediaRecorder WebM/Opus audio with missing container duration (`"N/A"`).
  - Normalizes audio to 16 kHz mono 16-bit PCM WAV and extracts exact duration from normalized PCM WAV frames (`frames / sample_rate`), preventing `422 Unprocessable Content` on live browser recordings.
- `backend/app/ai/voice_service.py`:
  - Passes verified WAV frame duration directly to Whisper transcription adapter.
- `backend/app/ai/service.py`:
  - Added time-only string normalization (`_is_time_only`) for `HH:MM` and `HH:MM:SS` (e.g. `"07:00:00"`), mapping them safely to `raw_time_expression` so Pydantic does not trigger `datetime_from_date_parsing` errors.
  - Added normalization for string placeholder target IDs (`"none"`, `"null"`, `"00000000-..."`) in `create_activity` operations.
- `backend/app/ai/prompt.py`:
  - Updated `SYSTEM_INSTRUCTION` (v5): strictly instructs the model that creating a new activity (`create_activity`) must **never** include `target_activity_id` (must remain `null`) and must **always** extract a non-empty string for `title` from user text (e.g. `"Run"` from `"Schedule Run Friday at 7am"`).
- `backend/app/ai/proposal_validator.py`:
  - Extended `_handle_query` logic: when user requests broader scheduling queries (e.g. `"this week"`, `"all"`, `"upcoming"`), the query searches across a wide scheduling window (`request_date - 7d` to `+30d`) instead of clamping strictly to today's single date.

---

## 3. End-to-End Testing Stages

```
┌─────────────────┐       ┌──────────────────────┐       ┌────────────────────────┐
│  Record / Type  │ ───>  │  Review & Confirm    │ ───>  │  Send Request / Answer │
└─────────────────┘       └──────────────────────┘       └────────────────────────┘
                                                                     │
                                                                     ▼
┌─────────────────┐       ┌──────────────────────┐       ┌────────────────────────┐
│ Inspect Result  │ <───  │  Save Proposal (✓)   │ <───  │  Clarify or Propose    │
└─────────────────┘       └──────────────────────┘       └────────────────────────┘
```

---

## 4. Environment & Startup Instructions

Run the following processes across separate terminal windows.

### Terminal A: Local Database (PostgreSQL)
Ensure PostgreSQL is active:
```bash
# macOS Homebrew service check
brew services list
# Or start directly if not running:
brew services start postgresql@16
```

### Terminal B: Whisper STT Server (Port 8178)
From repository root `/Users/herilvyas/Desktop/BreatheWise`:
```bash
whisper-server \
  --host 127.0.0.1 \
  --port 8178 \
  --model .local-ai/models/stt/ggml-small.en.bin \
  --threads 4 \
  --convert
```
*Note: Stays running once per development session. Uses Apple Silicon Metal acceleration.*

### Terminal C: LM Studio (Inference Provider, Port 1234)
Launch LM Studio, start local server on port 1234 with CORS enabled, loading the configured model (`qwen/qwen3-4b-2507` or compatible configured local model).
*Note: LM Studio is required for assistant interpretation, not transcription alone.*

### Terminal D: BreatheWise Backend (Port 8000)
From repository root:
```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Terminal E: BreatheWise Frontend (Port 5173)
From repository root:
```bash
cd frontend
npm run dev
```

*Note on Testing URL: Test in browser using `http://localhost:5173`. Accessing over a plain remote LAN HTTP address will block microphone access due to browser WebRTC/MediaDevices security restrictions.*

---

## 5. Detailed User Testing Walkthrough

Follow these exact steps in `http://localhost:5173/planner` (or testing view):

### Scenario A: Basic Voice Create
1. **Starting State:** Signed in, household selected. The card displays **"Assistant & Voice Studio (Iteration 2)"**.
2. **Action:** Click **"Start Recording"** under *Voice Recording (Review & Correction)*.
3. **Speak:** *"Schedule yoga tomorrow at 8 AM"*.
4. **Action:** Click **"Stop & Transcribe"**.
5. **Expected Intermediate UI:** Card shows spinner *"Transcribing..."*, then loads editable textarea with transcribed text, duration, and safeguard checks.
6. **Action:** Click **"Confirm Transcript"**. Notice green banner: *"Transcript Confirmed: [New Request] 'Schedule yoga tomorrow at 8 AM'"*.
7. **Action:** Click **"Send to Assistant"**.
8. **Expected Proposal:** Assistant card displays **"Pending Review"** and **"New Activity Proposal"** with Title: *"Yoga"*, Date: tomorrow's date, Start: `08:00`.
9. **Action:** Click **"Save Proposal"**. *(Important: Proposal changes are only committed after clicking Save Proposal).*
10. **Persistence Verification:** Banner displays *"Activity Saved: Activity ID: [UUID]"*. Click **"Inspect Activities"** to verify the new activity appears with status `planned`.

### Scenario B: Recognition Correction
1. **Action:** Click **"Record Again"** or start new recording. Speak: *"Schedule run Friday at 6 AM"*.
2. **Action:** Click **"Stop & Transcribe"**.
3. **Edit:** Change draft text in textarea to *"Schedule swimming Friday at 7 AM"*. Notice **"Edited"** pill appears and **"Confirm Transcript"** button is re-enabled.
4. **Action:** Click **"Confirm Transcript"**, then click **"Send to Assistant"**.
5. **Expected Result:** Proposal title is *"Swimming"* at 7:00 AM, proving the corrected draft was submitted rather than original speech. Click **"Save Proposal"** to store.

### Scenario C: Spoken Clarification
1. **Action:** Submit an intentionally ambiguous prompt (e.g., *"Move it to 10am"* when multiple activities exist, or *"Schedule test"* without a required parameter).
2. **Expected Intermediate UI:** Clarification card displays: Turn #, question: e.g. *"Which activity would you like to move?"*, and candidate match buttons.
3. **Voice UI Adaptation:** In the voice card, the banner updates to: **"Answering Clarification: [Question]"**.
4. **Action:** Click **"Start Recording"**, speak the answer (e.g. *"Yoga"*), and click **"Stop & Transcribe"**.
5. **Action:** Click **"Confirm Transcript"**. The button reads **"Send Answer"** (with badge *"Clarification Answer"*).
6. **Action:** Click **"Send Answer"**.
7. **Expected Result:** Assistant resolves the clarification and displays the updated proposal. Click **"Save Proposal"** to store.

### Scenario D: Edit Existing Activity
1. **Action:** Ensure an activity exists (e.g. *"Phase 4 Test Walk"*). Click **"Start Recording"**, speak: *"Move Phase 4 Test Walk to 10 AM"*.
2. **Action:** Confirm and click **"Send to Assistant"**.
3. **Expected Result:** Proposal shows **"Edit Activity Proposal"**, changing only scheduled time to 10:00 AM while preserving title and subject type.
4. **Action:** Click **"Save Proposal"**. Click **"Inspect Activities"** to confirm the updated schedule.

### Scenario E: Reject and No-Action Query
1. **Reject:** Generate any proposal. Type an optional reason in *"Optional reason if rejecting"* and click **"Reject & Discard"**. Banner confirms *"Proposal Discarded"*. Click **"Inspect Activities"** to verify no changes occurred.
2. **Query:** Speak or type *"Show my activities for this week"*.
3. **Expected Result:** Displays **"Query Results"** card listing all matching activities across the upcoming week without altering records.
4. **Negation:** Speak *"Do not cancel my walk"*. Assistant returns **"No Action Taken"** card preserving intent without altering records.

### Scenario F: Failure, Timeout, and Recovery
1. **Cancel Recording:** While recording, click **"Cancel"**. Recording stops immediately; no backend network upload is dispatched.
2. **Whisper Offline:** Stop Terminal B. Attempt to record and transcribe. UI displays: *"Local Whisper speech service is unavailable. Please check that whisper-server is running."* Typed assistant form remains fully functional.
3. **LM Studio Offline:** With Whisper running but LM Studio stopped, send a transcript. Transcription succeeds, but assistant displays: *"Request timed out. LM Studio took too long to reply. Your input is preserved."* The input is preserved for resubmission upon restoring the service.
4. **Stale Clarification Protection:** If a clarification is cancelled or reset while a transcript was confirmed for it, clicking send displays: *"The pending assistant question or context changed since you confirmed this transcript. Please re-confirm your transcript before sending."*

---

## 6. Verification Evidence Summary

- **Frontend TypeScript Build:** `npm --prefix frontend run build` (`tsc -b && vite build`) passed cleanly with zero errors.
- **Backend Test Suite:**
  - AI interpretation & schema contracts: 35 tests passed (`test_ai_interpretation.py`, `test_phase3a1_contracts.py`, `test_assistant_api.py`).
  - Voice transcription & audio conversion: 17 tests passed (`test_voice_transcription.py`).
  - Proposal apply & end-to-end typed loops: 19 tests passed (`test_proposal_apply.py`, `test_typed_loop_end_to_end.py`).
  - Overall combined relevant tests: 60 passed cleanly.

---

## 7. Phase Boundaries & Next Steps

- **Completed in Phase 4:** Whisper setup, VAD execution, transcription API, browser recording, editable review card, safeguard heuristics, spoken request submission, spoken clarification routing, consolidated testing UI, and runtime query/schema resilience.
- **Out of Scope for Phase 4 (Deferred to Future Phases):**
  - **Phase 5:** Kokoro TTS audio playback / spoken assistant voice responses.
  - **Phase 6:** Hands-free continuous conversational turn-taking, barge-in / interruption handling.
