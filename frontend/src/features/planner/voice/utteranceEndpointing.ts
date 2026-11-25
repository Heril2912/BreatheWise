/**
 * Lightweight adaptive audio-energy utterance endpointing state machine (Phase 6B.1 / repaired).
 *
 * Explicit states:
 *   waiting_for_speech -> speech_active -> possible_ending -> finalized
 *
 * Uses elapsed time (ms) rather than animation-frame counts.
 * Note: This is an acoustic energy detector, not a neural VAD or semantic
 * sentence-completeness model.
 */

export type EndpointingPhase =
  | 'waiting_for_speech'
  | 'speech_active'
  | 'possible_ending'
  | 'finalized'

export type FinalizationReason =
  | 'trailing_silence'
  | 'max_duration'
  | 'short_noise_discarded'
  | null

export interface EndpointingConfig {
  /** Minimum RMS energy above noise floor to begin speech onset. */
  speechStartRmsThreshold: number
  /** Lower RMS energy (hysteresis) below which trailing silence is counted. */
  speechStopRmsThreshold: number
  /** Elapsed ms of speech energy required to confirm onset (prevents single clicks). */
  onsetHoldMs: number
  /** Trailing silence duration (ms) before finalizing an utterance. */
  pauseThresholdMs: number
  /** Minimum speech duration (ms) to accept short replies like "yes", "no", "morning". */
  minSpeechDurationMs: number
  /** Hard maximum utterance duration (ms). */
  maxUtteranceMs: number
}

export const DEFAULT_ENDPOINTING_CONFIG: EndpointingConfig = {
  speechStartRmsThreshold: 0.016,
  speechStopRmsThreshold: 0.010,
  onsetHoldMs: 60,
  pauseThresholdMs: 1200,
  minSpeechDurationMs: 180,
  maxUtteranceMs: 30_000,
}

export interface EndpointingState {
  phase: EndpointingPhase
  isCapturing: boolean
  onsetCandidateMs: number | null
  speechStartMs: number | null
  lastSpeechMs: number | null
  trailingSilenceMs: number
  finalizedForCurrentUtterance: boolean
  finalizationReason: FinalizationReason
  noiseFloorRms: number
}

export function createInitialEndpointingState(): EndpointingState {
  return {
    phase: 'waiting_for_speech',
    isCapturing: false,
    onsetCandidateMs: null,
    speechStartMs: null,
    lastSpeechMs: null,
    trailingSilenceMs: 0,
    finalizedForCurrentUtterance: false,
    finalizationReason: null,
    noiseFloorRms: 0.005,
  }
}

export type EndpointingAction =
  | 'none'
  | 'start_capture'
  | 'finalize_utterance'
  | 'discard_silence'

export function stepEndpointing(
  state: EndpointingState,
  rms: number,
  nowMs: number,
  config: EndpointingConfig = DEFAULT_ENDPOINTING_CONFIG
): { nextState: EndpointingState; action: EndpointingAction } {
  if (!state.isCapturing) {
    // Slowly adapt noise floor only while waiting for speech (never during active speech)
    const updatedFloor =
      state.onsetCandidateMs === null
        ? state.noiseFloorRms * 0.95 + rms * 0.05
        : state.noiseFloorRms
    const onsetThreshold = Math.max(config.speechStartRmsThreshold, updatedFloor * 2.2)

    if (rms >= onsetThreshold) {
      const candidateStart = state.onsetCandidateMs ?? nowMs
      if (nowMs - candidateStart >= config.onsetHoldMs) {
        return {
          nextState: {
            phase: 'speech_active',
            isCapturing: true,
            onsetCandidateMs: null,
            speechStartMs: candidateStart,
            lastSpeechMs: nowMs,
            trailingSilenceMs: 0,
            finalizedForCurrentUtterance: false,
            finalizationReason: null,
            noiseFloorRms: updatedFloor,
          },
          action: 'start_capture',
        }
      }
      return {
        nextState: {
          ...state,
          onsetCandidateMs: candidateStart,
          noiseFloorRms: updatedFloor,
        },
        action: 'none',
      }
    }

    return {
      nextState: {
        ...state,
        onsetCandidateMs: null,
        noiseFloorRms: updatedFloor,
      },
      action: 'none',
    }
  }

  // Prevent duplicate finalization for the same utterance
  if (state.finalizedForCurrentUtterance) {
    return { nextState: state, action: 'none' }
  }

  const speechStartMs = state.speechStartMs ?? nowMs
  const lastSpeechMs = state.lastSpeechMs ?? nowMs
  const stopThreshold = Math.max(config.speechStopRmsThreshold, state.noiseFloorRms * 1.5)

  if (rms >= stopThreshold) {
    // Resumed or continuing speech cancels any pending ending window
    if (nowMs - speechStartMs >= config.maxUtteranceMs) {
      return {
        nextState: {
          ...state,
          phase: 'finalized',
          lastSpeechMs: nowMs,
          trailingSilenceMs: 0,
          finalizedForCurrentUtterance: true,
          finalizationReason: 'max_duration',
        },
        action: 'finalize_utterance',
      }
    }
    return {
      nextState: {
        ...state,
        phase: 'speech_active',
        lastSpeechMs: nowMs,
        trailingSilenceMs: 0,
      },
      action: 'none',
    }
  }

  // Trailing silence (possible_ending)
  const silenceElapsed = Math.max(0, nowMs - lastSpeechMs)
  if (silenceElapsed >= config.pauseThresholdMs) {
    const speechDuration = lastSpeechMs - speechStartMs
    if (speechDuration < config.minSpeechDurationMs) {
      return {
        nextState: {
          ...createInitialEndpointingState(),
          finalizationReason: 'short_noise_discarded',
        },
        action: 'discard_silence',
      }
    }
    return {
      nextState: {
        ...state,
        phase: 'finalized',
        trailingSilenceMs: silenceElapsed,
        finalizedForCurrentUtterance: true,
        finalizationReason: 'trailing_silence',
      },
      action: 'finalize_utterance',
    }
  }

  return {
    nextState: {
      ...state,
      phase: 'possible_ending',
      trailingSilenceMs: silenceElapsed,
    },
    action: 'none',
  }
}
