# Voice Phase 6C.1 Handoff: Automatic Spoken Responses and Playback-Aware Return to Listening

## 1. Changed Files & Reused Components
- `frontend/src/features/planner/voice/useConversationCoordinator.ts`: Integrated `useSpeechPlayer` for automatic spoken delivery of `ConversationResponseEvent.speakableText`, deduplication via `deliveredResponseIdsRef`, `'speech'` suspension ownership, `toggleSpeakerMute`, `stopSpeaking`, `retrySpeechPlayback`, and `activeCaption`.
- `frontend/src/features/planner/voice/ContinuousCaptureSection.tsx`: Added `generating_speech` / `speaking` status display, `Mute speaker` / `Unmute speaker`, `Stop response`, compact playback-linked caption, and `Play response` recovery control on `speechError`.

## 2. Response Identity & Automatic Delivery Deduplication
- Each `ConversationTurnResponse` produces a `ConversationResponseEvent` with `responseId = resp-${turn_id}`.
- `deliveredResponseIdsRef` tracks delivered `responseId`s so duplicate events or React rerenders never replay speech.

## 3. Suspension Ownership & State Transitions
- `'speech'` suspension is acquired **before** releasing `processing`, preventing any microphone restart gap between backend response completion and synthesis.
- `'speech'` suspension is released only when `speechPlayer.state` transitions out of `'generating' | 'playing'` to `'stopped' | 'idle' | 'muted' | 'error'`, or on explicit `stopSpeaking()` / `toggleSpeakerMute()`.
- Listening resumes only when `suspensionOwnersRef.current.size === 0` and the session remains active.

## 4. Caption Behavior & Timing Limitations
- `activeCaption` displays whole-response `speakableText` synchronized with `speechPlayer.state` (`generating`, `speaking`, `stopped`).
- Phrase/word-level highlighting is not implemented (no forced-alignment or word-timing model).

## 5. Mute, Stop, Permission & Failure Behavior
- **Mute speaker**: Prevents new automatic synthesis, stops active playback, releases `'speech'` suspension, and keeps text-response mode active.
- **Stop response**: Immediately stops playback and aborts pending synthesis without undoing any saved activity.
- **Speech failure / blocked autoplay**: Preserves the backend outcome and assistant text, displays `speechError`, and offers `Play response` (`retrySpeechPlayback()`) to retry speech only without resubmitting the turn.

## 6. Verification & Remaining Limitations
- Executed:
  - `cd frontend && node --test tests/utteranceEndpointing.test.ts` → `3 passed, 0 failed`.
  - `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded.
  - `cd frontend && npm run lint` (`oxlint src`) → `0 errors`.
- Live Kokoro + microphone walkthrough was not run in this headless/sandboxed pass.
- **Scope boundaries**:
  - Automatic spoken response and return-to-listening: implemented (build/lint verified).
  - Automatic interruption by user speech (barge-in): reserved for **Phase 6C.2**.
  - Broader reliability closure: **Phase 6C.3**.
  - Polished conversation frontend: **Phase 6D**.
