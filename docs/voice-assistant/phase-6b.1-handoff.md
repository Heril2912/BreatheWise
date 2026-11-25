# Voice Phase 6B.1 Handoff: Continuous Microphone Capture and Automatic Utterance Finalization

## 1. Files Changed
- `frontend/src/features/planner/voice/utteranceEndpointing.ts`: Pure adaptive audio-energy endpointing state machine (`stepEndpointing`, `DEFAULT_ENDPOINTING_CONFIG`).
- `frontend/src/features/planner/voice/useContinuousCapture.ts`: React hook managing continuous microphone capture, per-utterance `MediaRecorder` lifecycle, `transcribeAudio` submission, suspension/resume, and generation-token cleanup.
- `frontend/src/features/planner/voice/ContinuousCaptureSection.tsx` & `ContinuousCaptureSection.css`: Compact diagnostic UI integrated into `TypedAssistantSection.tsx`.
- `frontend/src/features/planner/TypedAssistantSection.tsx`: Renders `<ContinuousCaptureSection householdId={householdId} />`.
- `frontend/tests/utteranceEndpointing.test.ts`: Deterministic unit tests for speech onset, short-reply handling, silence discard, duplicate-finalization prevention, and max-duration cutoff.

## 2. Capture States & Event Contract for 6B.2
- `ContinuousCaptureState`: `'idle' | 'requesting_permission' | 'listening' | 'capturing' | 'transcribing' | 'suspended' | 'error' | 'ended'`
- `FinalizedTranscriptEvent`:
  ```ts
  {
    utteranceId: string
    sessionId: string
    householdId: string
    text: string
    outcome: TranscriptionOutcome
    capturedAt: string
  }
  ```
- **6B.2 Handoff**: `onFinalizedTranscript` is the integration point for Phase 6B.2 to submit finalized transcripts to `POST /conversations/sessions/{conversation_id}/turns`. In 6B.1, transcripts are only displayed in the diagnostic list.

## 3. Endpointing Strategy & Initial Tuning Values
- Uses a lightweight browser-side Web Audio RMS energy detector (`AnalyserNode.getFloatTimeDomainData`), not a neural VAD or semantic endpointing model.
- Initial tuning values (`DEFAULT_ENDPOINTING_CONFIG`):
  - `speechStartRmsThreshold`: `0.018`
  - `speechStopRmsThreshold`: `0.012`
  - `pauseThresholdMs`: `900`
  - `minSpeechDurationMs`: `180` (allows short replies like `"yes"`, `"no"`, `"done"`)
  - `maxUtteranceMs`: `30000`

## 4. Recording Format & Bounds
- Reuses `getSupportedAudioFormat()` (`audioFormats.ts`) and starts a fresh `MediaRecorder` per utterance so every finalized blob includes a complete container initialization header for backend decoding.
- Client byte ceiling: `9 * 1024 * 1024` bytes (matching `DEFAULT_RECORDING_LIMITS.maxBytes`).

## 5. Suspension & Cleanup
- Capture suspends during `transcribing` and resumes `listening` automatically after completion.
- `suspendCapture()` discards any in-progress clipped utterance without emitting a transcript.
- `endListening()`, household/session change, or unmount increments `generationRef.current`, aborts in-flight `transcribeAudio` requests, stops `MediaRecorder`, closes `AudioContext`, and stops all `MediaStream` tracks.

## 6. Verification & Remaining Limitations
- Executed:
  - `cd frontend && node --test tests/utteranceEndpointing.test.ts` → `3 passed, 0 failed`.
  - `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded.
  - `cd frontend && npm run lint` (`oxlint src`) → `0 errors`.
- Live microphone + Whisper verification remains pending (not executed in this headless/sandboxed pass).
- **Scope boundaries**:
  - Automatic utterance capture/transcription: implemented (verified via deterministic unit tests and build/lint).
  - Automatic conversational submission: reserved for Phase 6B.2.
  - Spoken response loop / interruption: later Phase 6C.
  - Polished conversation interface: later Phase 6D.
