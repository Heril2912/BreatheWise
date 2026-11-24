# BreatheWise Iteration 2, Voice Phase 4B — Consolidated Handoff: Speech Technology Setup, Recognition Baseline, Review, and Safeguards

**Document Version:** 1.0  
**Date:** 2026-11-24  
**Working Branch:** `backend-ai`  
**Checkpoint:** Consolidated Phase 4B Completion (Subphases 4B.1, 4B.2, and 4B.3)  

---

## 1. Executive Summary & Scope

Phase 4B establishes a verified local speech baseline and delivers client-side transcript review, correction provenance, and recognition safeguards.

### Major Deliverables Covered across Subphases:
1. **Phase 4B.1 (Speech Setup, VAD Verification & Baseline Evaluation)**:
   - Verified Homebrew `whisper-server`, `whisper-cli` (v1.9.4), and `ffmpeg` (v9.0.2) using Apple Silicon M5 Pro Metal GPU + CPU backends.
   - Preserved symlinked English model `.local-ai/models/stt/ggml-small.en.bin` (source in `/Users/herilvyas/Desktop/AI-Hiring/models/whisper/`) and Silero VAD model `.local-ai/models/stt/ggml-silero-v6.2.0.bin`.
   - Confirmed actual Silero VAD inference: chunk probability evaluation, leading/trailing silence trimming (40.7% audio reduction on speech sample), and complete decode bypass on silence (0 speech segments detected).
   - Evaluated 6 baseline samples: confirmed preservation of negation (*"Do not cancel"*), quantities (*"15 minutes, not 50"*), short affirmations/negations (*"Yes"*, *"No"*), and silence suppression.
2. **Phase 4B.2 (Transcript Review, Editing, Retry & Discard)**:
   - Implemented in-memory `TranscriptReviewState` model strictly preserving immutable `originalText` while exposing editable `draftText`.
   - Built interactive review interface with character counter (max 2000 chars matching downstream `InterpretationRequestPayload`), "Edited" badge, "Reset Edits", "Record Again", and "Discard" controls.
   - Enforced review confirmation invalidation: any draft edit after confirmation immediately invalidates `isConfirmed` and clears `reviewedText`.
   - Reversible "Show Original Recognition" compact disclosure.
3. **Phase 4B.3 (Recognition Safeguards, Focused Verification & Closure)**:
   - Built explainable safeguard heuristics detecting special token hallucinations (e.g. `[BLANK_AUDIO]`, `(music)`) and abnormal word rates (>10 words in <1.2s audio).
   - Added review instruction prompting scrutiny of critical fields: names, dates, times, quantities, and negation.
   - Guarded short affirmative/negative replies (`"Yes"`, `"No"`, `"Done"`): valid for review, but strictly prevented from auto-approving proposals or mutating activities.
   - Household & generation isolation: aborts in-flight uploads on household switch, logout, or unmount, and discards obsolete async responses.

---

## 2. Changed Files

### Frontend:
- `frontend/src/features/planner/voice/transcriptReviewModel.ts` *(new)*: In-memory review state model, 2000-char boundary, reset/confirmation transitions, and `evaluateRecognitionWarnings` safeguards.
- `frontend/src/features/planner/voice/VoiceRecordingSection.tsx`: Editable review card, confirmation workflows, safeguard warning callouts, original text comparison disclosure, retry/discard controls, and generation isolation.
- `frontend/src/features/planner/voice/VoiceRecordingSection.css`: Scoped styling for editor textarea, safeguard warnings, status badges, and mobile-friendly control layouts.
- `frontend/src/api/client.ts`: Extended `ApiError` to carry structured `code` property from backend error responses.
- `frontend/src/api/assistant.ts`: Added `TranscriptResult`, `TranscriptionOutcome`, and `transcribeAudio()` API method.
- `frontend/src/features/planner/TypedAssistantSection.tsx`: Embedded `VoiceRecordingSection` into the planner interface without disrupting typed workflows.

### Backend (from Phase 4A.2, preserved & verified):
- `backend/app/ai/router.py`: `POST /api/v1/households/{household_id}/assistant/transcribe` endpoint with auth, CSRF, and membership checks.
- `backend/app/ai/audio.py`: Upload byte capping, container validation, ffprobe inspection, and ffmpeg 16 kHz WAV normalization.
- `backend/app/ai/whisper_adapter.py`: Async adapter for local `whisper-server` `/inference` with concurrency semaphore.
- `backend/app/ai/voice_service.py`: Pipeline coordinator with guaranteed temp file cleanup.
- `backend/app/core/config.py`: Whisper configuration and limits.
- `backend/app/ai/schemas.py`: `TranscriptResult` contracts.
- `backend/app/ai/exceptions.py`: Audio and speech error definitions.
- `backend/tests/test_voice_transcription.py`: 17 backend integration and unit tests.

---

## 3. Review Contracts & Semantic Actions

### Review State Model (`TranscriptReviewState`):
```typescript
interface TranscriptReviewState {
  requestId: string
  originalText: string          // Immutable raw recognition output from Whisper
  draftText: string             // Current editable text
  reviewedText: string | null   // Populated ONLY when explicitly confirmed
  isEdited: boolean             // draftText !== originalText
  isConfirmed: boolean          // Explicitly confirmed by user
  reviewedAt: string | null     // UI display metadata timestamp
  audioDurationSeconds: number  // Measured duration
  generationId: string          // Invalidates stale async responses
  warnings: RecognitionWarning[]// Heuristic safeguard notices
}
```

### Action Semantics:
| Action | Draft Text | Original Text | Confirmed Status | Warnings | Backend Network Traffic |
|---|---|---|---|---|---|
| **User Types** | Updates `draftText` | Preserved unchanged | Invalidated (`isConfirmed: false`, `reviewedText: null`) | Preserved for reference | None |
| **Confirm Transcript** | Trimmed `draftText` | Preserved unchanged | Validated (`isConfirmed: true`, `reviewedText` set) | Preserved | None (Local only) |
| **Reset Edits** | Restored to `originalText` | Preserved unchanged | Invalidated | Preserved | None |
| **Discard** | Cleared (`null`) | Cleared (`null`) | Cleared (`null`) | Cleared | None |
| **Record Again** | Cleared (`null`) | Cleared (`null`) | Cleared (`null`) | Cleared | Aborts pending request; starts mic |
| **Household Switch** | Cleared (`null`) | Cleared (`null`) | Cleared (`null`) | Cleared | Aborts in-flight uploads |

---

## 4. Recognition Safeguards & Short-Reply Behavior

1. **Conservative Hallucination Warning**:
   - Matches bracketed/parenthesized non-speech tokens generated by Whisper (e.g. `[BLANK_AUDIO]`, `(music)`, `[applause]`).
   - Surfaces warning: *"The audio decoder generated a non-speech or bracketed marker. Please check your recording or edit the text."*
   - Text remains editable; it is never deleted silently.
2. **Abnormal Word Rate Warning**:
   - Detects over 10 words in audio shorter than 1.2 seconds (symptom of decoder repetition loops).
   - Surfaces warning: *"An unusually high word count was transcribed for a short audio clip. Please verify the text matches what you spoke."*
3. **Critical Meaning Scrutiny**:
   - Visible review instruction prompts: *"Review and correct any speech recognition mistakes below before confirming. Pay special attention to names, dates, times, quantities, and negation."*
4. **Short Affirmative / Negative Replies**:
   - Utterances such as `"Yes"`, `"No"`, and `"Done"` survive Silero VAD (`threshold=0.50`, `min_speech_duration=250ms`).
   - They remain valid reviewable transcripts in the UI.
   - **Non-Approval Invariant**: Confirming `"Yes"` or `"Done"` is strictly local text review. It **never** auto-approves a pending proposal, completes an activity, or resolves a clarification.

---

## 5. Temporary Data Lifecycle & Isolation

1. **Zero Database / Persistent Storage**:
   - Review drafts, original recognition texts, and confirmation timestamps live solely in React component state.
   - No database tables, migrations, `localStorage`, `sessionStorage`, `IndexedDB`, or telemetry logging are created.
2. **Backend Audio Lifecycle**:
   - Audio is streamed to isolated per-request directories (`.local-ai/tmp/stt/req_<id>/`).
   - Cleaned up in `finally` blocks upon completion or failure.
   - Startup recovery in `lifespan` purges stale temporary directories older than 60 minutes.
3. **Lifecycle & Response Ordering**:
   - Changing households or unmounting immediately aborts in-flight network requests via `AbortController`, increments `generationId`, and resets review state.
   - Late responses from previous recordings cannot overwrite active drafts or repopulate other households.

---

## 6. Verification Results

1. **Frontend Production Build**:
   ```bash
   npm --prefix frontend run build
   ```
   *Result:* Clean TypeScript typecheck and Vite production build (0 errors).
2. **Frontend Linter**:
   ```bash
   npm --prefix frontend run lint
   ```
   *Result:* 0 errors.
3. **Backend Transcription Test Suite**:
   ```bash
   backend/.venv/bin/pytest backend/tests/test_voice_transcription.py
   ```
   *Result:* 17 passed in 0.39s.
4. **Baseline Sample Inference (4B.1 Live Checks)**:
   - Sample 1: *"Add a walk tomorrow at seven in the morning."* → `"Add a walk tomorrow at 7 in the morning."` (~260 ms).
   - Sample 2: *"Do not cancel tomorrow's walk."* → `"Do not cancel tomorrow's walk."` (Negation preserved).
   - Sample 3: *"I walked fifteen minutes, not fifty."* → `"I walked 15 minutes, not 50."` (Quantities preserved).
   - Sample 4: *"Yes."* → `"Yes."` (Short reply preserved).
   - Sample 5: *"No."* → `"No."` (Short reply preserved).
   - Sample 6: Silence (3.0s) → Empty transcript (0 VAD speech segments, decode bypassed).

---

## 7. Short User-Run Live Verification Sequence

1. **Start Whisper Server** (in project root):
   ```bash
   whisper-server \
     --host 127.0.0.1 \
     --port 8178 \
     --model .local-ai/models/stt/ggml-small.en.bin \
     --language en \
     --vad \
     --vad-model .local-ai/models/stt/ggml-silero-v6.2.0.bin
   ```
2. **Start Backend & Frontend**:
   ```bash
   cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
   cd frontend && npm run dev
   ```
3. **Review & Edit Walkthrough**:
   - Sign in at `http://localhost:5173`.
   - Click **Record Voice Note**, speak *"Add a walk tomorrow at 7am"*, then click **Stop & Transcribe**.
   - In the **Review Transcription** card, edit the text (e.g. change to *"Add a yoga session tomorrow at 8am"*).
   - Observe the yellow **Edited** pill badge and toggle **Show Original Recognition** to verify the original text is preserved.
   - Click **Reset Edits**: observe the draft reverts to the original recognized text and the Edited badge disappears.
   - Edit again and click **Confirm Transcript**: observe the green **✓ Confirmed** status and the non-approval disclaimer.
   - Modify the confirmed text: observe that confirmation is immediately revoked.
   - Click **Discard**: verify the entire review card is removed and the interface returns to the idle record button without affecting typed assistant inputs.

---

## 8. Clear Boundary to Phase 4C

- **Phase 4B is COMPLETE**: Speech technology setup (4B.1), transcript review and correction (4B.2), and recognition safeguards with verification (4B.3) are fully delivered.
- **Phase 4C Boundary**: Submitting confirmed reviewed speech into the existing interpretation endpoint (`POST .../assistant/interpret`), clarifying ambiguous speech, and proposal workflows will be implemented exclusively in Phase 4C.
