# Voice Phase 6C.2 Handoff: User Interruption, Obsolete-Response Cancellation, and Spoken Corrections

## 1. Changed Files
- `frontend/src/features/planner/voice/useContinuousCapture.ts`: Enabled `echoCancellation`, `noiseSuppression`, and `autoGainControl` on `getUserMedia`; added `allowBargeInWhileSuspended` and `onBargeInDetected` using `BARGE_IN_RMS_THRESHOLD = 0.045` over `BARGE_IN_SUSTAINED_FRAMES = 4` frames in the existing `requestAnimationFrame` loop.
- `frontend/src/features/planner/voice/useConversationCoordinator.ts`: Added `handleBargeInDetected` (stops `speechPlayer`, releases `'speech'` suspension, transitions to `'capturing'`) and strict anchored playback-control routing (`STOP_TALKING_RE`, `BARE_STOP_RE`, `END_CONVERSATION_RE`).
- `frontend/src/features/planner/voice/ContinuousCaptureSection.tsx`: Updated state label to `speaking (interruption available)` while `speechState === 'playing'`.

## 2. Detection & Echo-Handling Strategy
- Reuses the single `MediaStream` and `AudioContext` with browser `echoCancellation`, `noiseSuppression`, and `autoGainControl` enabled.
- Barge-in monitoring is active **only** when `speechPlayer.state === 'playing'` and `'manual'` pause is not held.
- Requires 4 consecutive frames above `0.045` RMS before interrupting, reducing false self-triggers from brief speaker clicks or low-level echo.
- Explicit `Stop response` and `Mute speaker` remain available as immediate fallbacks.

## 3. Playback-Control Semantics
- `"Stop talking"` / `"Stop speaking"` / bare `"Stop"`: Stops assistant speech locally without mutating or cancelling any saved task.
- `"End the conversation"` / `"Stop listening"`: Ends the conversation session and stops microphone capture.
- Negated or domain phrases like `"Do not stop my walk"` or `"Cancel tomorrow's walk"` do **not** match the anchored control regexes and route normally to the backend.

## 4. Verification & Limitations
- Executed:
  - `cd frontend && node --test tests/utteranceEndpointing.test.ts` → `3 passed, 0 failed`.
  - `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded.
  - `cd frontend && npm run lint` (`oxlint src`) → `0 errors`.
- Live loudspeaker + microphone barge-in testing was not run in this headless/sandboxed pass and remains pending.
- Broader reliability closure belongs to **Phase 6C.3**, and the polished conversation frontend belongs to **Phase 6D**.
