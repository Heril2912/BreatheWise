# Voice Phase 6C Closure Handoff (6C.1 – 6C.3)

## 1. Consolidated Capability Evidence Table

| Capability | Status | Deterministic Verification | Live Verification |
|---|---|---|---|
| Conversation sessions & `ask_before_saving` policy (6A.1) | Implemented | `test_phase6a1_conversation_sessions.py` (6 passed) | Pending |
| Finalized-turn execution, auto-apply & idempotency (6A.2) | Implemented | `test_phase6a2_finalized_turns.py` (3 passed, mocked LLM) | Pending |
| Continuous capture & RMS endpointing (6B.1) | Implemented | `utteranceEndpointing.test.ts` (3 passed) + `tsc -b` / `oxlint` | Pending |
| Automatic turn submission & recovery (6B.2) | Implemented | `tsc -b && vite build` + `oxlint` (0 errors) | Pending |
| Automatic Kokoro speech & suspension ownership (6C.1) | Implemented | `tsc -b && vite build` + `oxlint` (0 errors) | Pending |
| Barge-in interruption & playback-control routing (6C.2) | Implemented | `tsc -b && vite build` + `oxlint` (0 errors) | Pending |
| Background-tab conservative suspension (6C.3) | Implemented | `tsc -b && vite build` + `oxlint` (0 errors) | Pending |

## 2. State & Resource Ownership
- **Conversation & Turn**: `useConversationCoordinator` owns `session`, `generationRef`, `inFlightTurnRef`, `pendingRecovery`, and `suspensionOwnersRef` (`Set<string>`).
- **Microphone & Audio Graph**: `useContinuousCapture` owns the single `MediaStream`, `AudioContext`, `AnalyserNode`, `MediaRecorder`, `requestAnimationFrame` loop, and `visibilitychange` listener.
- **Speech Synthesis & Playback**: `useSpeechPlayer` owns the single `HTMLAudioElement`, `AbortController`, object URLs, and 120s / 5 MB replay buffer.
- **Cancellation**: Aborting synthesis or HTTP turn delivery discards client delivery; in-flight backend/Kokoro CPU work may finish boundedly on the server.

## 3. Recovery Behavior by Failing Stage
- **Transcription failure**: Capture transitions to `error`; no turn is submitted or activity mutated.
- **Turn / Network / Timeout failure**: `pendingRecovery` preserves `(turnId, text, expectedRevision)` in `recovering` state; `retryPendingTurn()` reuses the exact `turnId` idempotently.
- **TTS / Playback failure**: Backend outcome and assistant text remain intact; `Play response` (`retrySpeechPlayback()`) retries speech only.
- **Background tab (`visibilitychange` -> `hidden`)**: Suspends active capture and discards clipped partial audio.

## 4. Service Startup & Health-Check Reference (Repository-Verified)
- **PostgreSQL**: Local PostgreSQL instance configured via `DATABASE_URL`.
- **Whisper STT**: Bound to `http://127.0.0.1:8178` (`WHISPER_BASE_URL`, max 10 MB / 120s).
- **Kokoro TTS**: Bound to `http://127.0.0.1:7861` (`KOKORO_BASE_URL`, `.local-ai/kvenv`, max 5 MB / 60s).
- **Main Backend**: FastAPI in `backend/.venv` (`uvicorn app.main:app`).
- **Frontend**: Vite dev server in `frontend/` (`npm run dev`).

## 5. Checks Executed
- `cd backend && .venv/bin/pytest tests/test_phase6a1_conversation_sessions.py tests/test_phase6a2_finalized_turns.py -q` → `9 passed, 1 warning in 1.86s`.
- `cd frontend && node --test tests/utteranceEndpointing.test.ts` → `3 passed, 0 failed`.
- `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded.
- `cd frontend && npm run lint` (`oxlint src`) → `0 errors`.

## 6. Phase 6D Entry Requirements
- Backend session, policy, and finalized-turn contracts (6A.1–6A.2) and frontend capture/coordinator/speech hooks (6B.1–6C.3) are in place and build/lint clean.
- Live end-to-end audio walkthrough (Whisper + LM Studio + Kokoro + browser mic/speakers) remains to be executed during Phase 6D/6E acceptance.
