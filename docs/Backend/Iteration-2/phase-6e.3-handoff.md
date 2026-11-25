# Voice Phase 6E Handoff: Combined Conversation Acceptance & Phase 6 Closure (6E.1 – 6E.6)

**Closure Status:** Implementation complete; specified live acceptance pending (all deterministic backend + frontend checks passed; live browser audio/LM Studio/Whisper/Kokoro walkthrough not executed in this headless/sandboxed environment).
**Branch / Base Commit:** `backend-ai` @ `170d71d` (with 6E.1–6E.6 local edits).

## 1. Consolidated Scope (6E.1 – 6E.6)
- **6E.1 – 6E.3**: Operation-accurate task summaries (`Saved`, `Updated`, `Cancelled`, `Completed`, `Reopened`, `Recorded`), `"Awaiting your reply"` clarification indicator, idempotent `turn_id` recovery, audio-only failure recovery (`retrySpeechPlayback()`), background-tab capture suspension (`visibilitychange`), and neutral `#faf7f5` / charcoal UI polish.
- **6E.4 (Capture & Pre-roll Repair)**:
  - Replaced per-utterance `MediaRecorder` chunking in `useContinuousCapture.ts` with a 400 ms bounded PCM `PreRollRingBuffer` + `encodeMonoWav16BitBlob` (`pcmWavEncoder.ts`), eliminating clipped initial consonants and WebM container-header fragility.
  - Fixed the `sessionId` unmount-effect bug that tore down the stream on `'inactive'` → `<uuid>` transition, added `ctx.resume()`, `track.onended` device-loss handling, explicit 4-state `utteranceEndpointing.ts` (`waiting_for_speech` → `speech_active` → `possible_ending` → `finalized`), and collapsed `Audio diagnostics` in `ConversationPage.tsx`.
- **6E.5 (Schema, Error & Session Stability Repair)**:
  - Added `"maxLength": 500` to `query_text` in `backend/app/ai/prompt.py` to match `RawProposedQueryActivities`.
  - Fixed `reply_to_clarification` call in `turn_orchestrator.py` (passing `workflow_id` and `clarification_id` inside `ClarificationReplyPayload`), refreshed `conv.expires_at` on each turn, selected direct second-person clarification questions via `_select_direct_clarification_question`, and sanitized raw Pydantic `ValidationError` messages before rendering `display_text` / `speakable_text`.
- **6E.6 (Combined Acceptance & Closure)**:
  - Verified all deterministic backend/frontend suites, build, and lint; consolidated documentation here.

## 2. Capability Evidence Table

| Capability | Implemented | Deterministic Evidence | Live Evidence | Limitation |
|---|---|---|---|---|
| 400ms PCM pre-roll & WAV encoding | Yes | `pcmWavEncoder.test.ts` (2 passed) | Pending | Requires live browser mic |
| Acoustic endpointing & short replies | Yes | `utteranceEndpointing.test.ts` (5 passed) | Pending | RMS energy, not semantic VAD |
| Session lifecycle & `ask_before_saving` | Yes | `test_phase6a1_conversation_sessions.py` (6 passed) | Pending | — |
| Finalized turns, clarification & error sanitization | Yes | `test_phase6a2_finalized_turns.py` (5 passed, mocked LLM) | Pending | Mocked LLM in CI/sandbox |
| Neutral `#faf7f5` UI, reactive orb & typed fallback | Yes | `tsc -b && vite build` + `oxlint` (0 errors) | Pending | Headless env; no screenshots |
| Automatic TTS & barge-in interruption | Yes | Build/lint verified | Pending | Loudspeaker echo depends on hardware AEC |

## 3. Checks Executed
- Backend: `cd backend && .venv/bin/pytest tests/test_phase6a1_conversation_sessions.py tests/test_phase6a2_finalized_turns.py -q` → `11 passed, 1 warning in 2.26s`.
- Frontend:
  - `cd frontend && node --test tests/utteranceEndpointing.test.ts tests/pcmWavEncoder.test.ts` → `7 passed, 0 failed`.
  - `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded.
  - `cd frontend && npm run lint` (`oxlint src`) → `0 errors`.

## 4. Startup, Navigation & User Acceptance Walkthrough
- **Route**: `/assistant/conversation` (or click `"Open Conversation"` in the planner's Continuous Conversation section).
- **Services**:
  - PostgreSQL (`DATABASE_URL`)
  - Whisper STT (`http://127.0.0.1:8178`)
  - LM Studio (local OpenAI-compatible server)
  - Kokoro TTS (`.local-ai/kvenv`, `http://127.0.0.1:7861`)
  - Backend (`backend/.venv`): `uvicorn app.main:app --reload`
  - Frontend (`frontend/`): `npm run dev`
- **Walkthrough**:
  1. Open `/assistant/conversation` and click **Start conversation**.
  2. Create a task (`"Add a test walk tomorrow at seven AM"`), edit it (`"Actually, make it eight AM"`), and query it (`"When is my test walk?"`).
  3. Trigger a clarification (`"More days"`), answer or change topic (`"have to remove that"`), and verify no 500 or raw Pydantic error appears.
  4. Toggle **Ask before saving changes** ON, propose a change, and confirm by voice.
  5. Test **Mute speaker**, **Stop response**, **Pause mic**, and **End conversation**.

## 5. Phase 7 Entry Requirements
- Complete the live 8–10 turn browser audio walkthrough above against running PostgreSQL, Whisper, LM Studio, and Kokoro services.

## 6. Post-6E.6 Focused Repairs (Cancellation, Summaries & Pitch/Loudness Orb)
- **Updated Summary & Grounded Title**: `_extract_title_and_op` in `turn_orchestrator.py` and `renderTaskSummary` in `ConversationPage.tsx` now read `proposed_changes.title` / `before_state.title` (and `scheduled_date`) for `UpdateActivityPreview`, fixing empty `UPDATED` cards and generic `"your activity"` confirmations.
- **Contentful `"No, ..."` & Multi-Target `"Both"`**: Added prompt guidance in `prompt.py` so `"No, <selection>"` resolves the selected candidate and multi-target requests (`"Remove both..."`) ask which one to cancel first instead of returning `no_action` (`"I won't make any changes"`).
- **Pitch & Loudness VoiceOrb**: Added perceptual loudness (`Math.pow(Math.max(0, rms - 0.004) * 12, 0.65)`) and autocorrelation pitch estimation (`estimatePitchNormalized`, 80–350 Hz with voicing confidence gating) in `pcmWavEncoder.ts` + `useContinuousCapture.ts`, driving `VoiceOrb` core + halo scale.
- **Verified**: `test_phase6a1_conversation_sessions.py` + `test_phase6a2_finalized_turns.py` (`11 passed`), `utteranceEndpointing.test.ts` + `pcmWavEncoder.test.ts` (`7 passed`), `tsc -b && vite build`, and `oxlint src` (`0 errors`). Live audio/pitch verification remains pending in your browser.
