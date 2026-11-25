/**
 * Lightweight adaptive audio-energy utterance endpointing state machine (Phase 6B.1).
 *
 * Note: This is an initial browser-side audio-energy detector, not a neural VAD
 * or semantic endpointing model.
 */

export interface EndpointingConfig {
  /** Minimum RMS energy above noise floor to trigger speech onset. */
  speechStartRmsThreshold: number
  /** RMS energy below which trailing silence is counted. */
  speechStopRmsThreshold: number
  /** Trailing silence duration (ms) before finalizing an utterance. */
  pauseThresholdMs: number
  /** Minimum speech duration (ms) to accept short replies like "yes", "no", "done". */
  minSpeechDurationMs: number
  /** Hard maximum utterance duration (ms). */
  maxUtteranceMs: number
}

export const DEFAULT_ENDPOINTING_CONFIG: EndpointingConfig = {
  speechStartRmsThreshold: 0.018,
  speechStopRmsThreshold: 0.012,
  pauseThresholdMs: 900,
  minSpeechDurationMs: 180,
  maxUtteranceMs: 30_000,
}

export interface EndpointingState {
  isCapturing: boolean
  speechStartMs: number | null
  lastSpeechMs: number | null
  finalizedForCurrentUtterance: boolean
  noiseFloorRms: number
}

export function createInitialEndpointingState(): EndpointingState {
  return {
    isCapturing: false,
    speechStartMs: null,
    lastSpeechMs: null,
    finalizedForCurrentUtterance: false,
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
    // Slowly adapt noise floor while listening
    const updatedFloor = state.noiseFloorRms * 0.95 + rms * 0.05
    const onsetThreshold = Math.max(config.speechStartRmsThreshold, updatedFloor * 2.2)

    if (rms >= onsetThreshold) {
      return {
        nextState: {
          isCapturing: true,
          speechStartMs: nowMs,
          lastSpeechMs: nowMs,
          finalizedForCurrentUtterance: false,
          noiseFloorRms: updatedFloor,
        },
        action: 'start_capture',
      }
    }

    return {
      nextState: { ...state, noiseFloorRms: updatedFloor },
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
    // Still speaking; check hard max utterance duration
    if (nowMs - speechStartMs >= config.maxUtteranceMs) {
      return {
        nextState: { ...state, lastSpeechMs: nowMs, finalizedForCurrentUtterance: true },
        action: 'finalize_utterance',
      }
    }
    return {
      nextState: { ...state, lastSpeechMs: nowMs },
      action: 'none',
    }
  }

  // Trailing silence
  const silenceElapsed = nowMs - lastSpeechMs
  if (silenceElapsed >= config.pauseThresholdMs) {
    const speechDuration = lastSpeechMs - speechStartMs
    if (speechDuration < config.minSpeechDurationMs) {
      return {
        nextState: createInitialEndpointingState(),
        action: 'discard_silence',
      }
    }
    return {
      nextState: { ...state, finalizedForCurrentUtterance: true },
      action: 'finalize_utterance',
    }
  }

  return { nextState: state, action: 'none' }
}
