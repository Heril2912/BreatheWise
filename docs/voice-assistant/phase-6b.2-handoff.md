# Voice Phase 6B.2 Handoff: Automatic Conversational Submission and Reliable Turn Coordination

## 1. Changed Files & Reused Contracts
- `frontend/src/api/assistant.ts`: Added `ConversationSessionOut`, `ConversationTurnRequest`, `ConversationTurnResponse`, `startOrResumeConversationSession`, `getConversationSession`, `updateConversationSessionPolicy`, `endConversationSession`, and `submitFinalizedConversationTurn`.
- `frontend/src/features/planner/voice/useConversationCoordinator.ts`: Implemented `useConversationCoordinator` coordinating `useContinuousCapture` (6B.1) with the 6A.1/6A.2 backend APIs.
- `frontend/src/features/planner/voice/ContinuousCaptureSection.tsx`: Updated diagnostic UI with Start/End conversation, Pause/Resume microphone, `"Ask before saving changes"` toggle, recoverable error/retry/reconcile controls, and user/assistant message list.
- `frontend/src/features/planner/TypedAssistantSection.tsx`: Wired `onActivityApplied={refreshActivities}` into `<ContinuousCaptureSection />`.

## 2. Session & Turn Lifecycle
- **Start**: `startConversation()` calls `startOrResumeConversationSession`, stores authoritative `ask_before_saving` and `revision`, and only then starts microphone capture.
- **Turn Execution**: Each `FinalizedTranscriptEvent` from `useContinuousCapture` is validated against `session.conversation_id`, suspends capture (`processing`), submits `submitFinalizedConversationTurn` with `turn_id: event.utteranceId` and `expected_revision: session.revision`, refreshes activities on `result_kind === 'applied'`, and resumes listening when no suspension owners remain.
- **End**: `endConversation()` immediately stops capture, aborts in-flight turn requests, increments `generationRef`, and calls `endConversationSession` idempotently.

## 3. Idempotency, Recovery, and Revision Behavior
- On turn failure or timeout, `pendingRecovery` preserves the exact `turnId`, `text`, and `expectedRevision` and transitions to `recovering` (pausing automatic capture).
- `retryPendingTurn()` re-submits the exact same `turnId` and `text` without creating duplicate user messages or duplicate activities.
- `reconcileSession()` re-fetches `getConversationSession` to reconcile authoritative state.

## 4. Confirmation Toggle Semantics
- `"Ask before saving changes"` reads `session.ask_before_saving` (default `false`).
- Disabled while `starting`, `capturing`, `transcribing`, `processing`, `updating_preference`, or `recovering`.
- Calls `updateConversationSessionPolicy` with `expected_revision`; updates state only after backend acknowledgment.

## 5. Response Handoff & Capture Suspension for Phase 6C
- `ConversationResponseEvent` (`lastResponseEvent` / `onResponseReady`) provides `responseId`, `conversationId`, `turnId`, `resultKind`, `displayText`, `speakableText`, `proposalId`, `appliedActivityId`, and `isSessionValid()`.
- `acquireSuspension(owner)` / `releaseSuspension(owner)` use a reference-counted `Set<string>` so Phase 6C playback can hold capture suspended and release it only when playback completes.

## 6. Verification & Remaining Limitations
- Executed:
  - `cd frontend && node --test tests/utteranceEndpointing.test.ts` → `3 passed, 0 failed`.
  - `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded.
  - `cd frontend && npm run lint` (`oxlint src`) → `0 errors`.
- Live end-to-end microphone + Whisper + LM Studio conversation was not run in this headless/sandboxed pass.
- **Scope boundaries**:
  - Automatic voice-to-conversational-backend submission: implemented (build/lint verified).
  - Assistant responses are currently displayed as text.
  - Automatic TTS, playback-aware return to listening, and interruption remain **Phase 6C** work.
  - The dedicated polished interface remains **Phase 6D**.
