import test from 'node:test'
import assert from 'node:assert/strict'
import {
  createInitialEndpointingState,
  DEFAULT_ENDPOINTING_CONFIG,
  stepEndpointing,
} from '../src/features/planner/voice/utteranceEndpointing.ts'

test('initial silence and single-frame click do not trigger capture', () => {
  let state = createInitialEndpointingState()

  for (let t = 0; t <= 500; t += 100) {
    const step = stepEndpointing(state, 0.002, t, DEFAULT_ENDPOINTING_CONFIG)
    assert.equal(step.action, 'none')
    state = step.nextState
  }

  // Single 16ms spike above threshold does not meet onsetHoldMs (60ms)
  let spike = stepEndpointing(state, 0.05, 516, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(spike.action, 'none')
  state = spike.nextState

  // Drops back to silence
  spike = stepEndpointing(state, 0.002, 540, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(spike.action, 'none')
  assert.equal(spike.nextState.isCapturing, false)
})

test('short reply ("yes" / "morning") -> sustained pause finalizes once', () => {
  let state = createInitialEndpointingState()

  // Onset held >= 60ms
  let step = stepEndpointing(state, 0.05, 200, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
  state = step.nextState

  step = stepEndpointing(state, 0.05, 270, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'start_capture')
  state = step.nextState

  // Short reply continues for 220ms (> 180ms minSpeechDurationMs)
  step = stepEndpointing(state, 0.04, 490, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
  state = step.nextState

  // Natural pause (700ms < 1200ms) does not finalize yet
  step = stepEndpointing(state, 0.002, 1190, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
  state = step.nextState

  // Trailing silence >= 1200ms finalizes once
  step = stepEndpointing(state, 0.002, 1700, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'finalize_utterance')
  state = step.nextState

  // Subsequent ticks do not emit duplicate finalization
  step = stepEndpointing(state, 0.002, 2000, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
})

test('natural mid-sentence pause followed by resumed speech stays one utterance', () => {
  let state = createInitialEndpointingState()
  state = stepEndpointing(state, 0.05, 100, DEFAULT_ENDPOINTING_CONFIG).nextState
  const start = stepEndpointing(state, 0.05, 170, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(start.action, 'start_capture')
  state = start.nextState

  // Speak until 600ms
  state = stepEndpointing(state, 0.04, 600, DEFAULT_ENDPOINTING_CONFIG).nextState

  // Pause for 800ms (< 1200ms) -> possible_ending
  const pausing = stepEndpointing(state, 0.002, 1400, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(pausing.action, 'none')
  assert.equal(pausing.nextState.phase, 'possible_ending')
  state = pausing.nextState

  // Resume speaking -> cancels pending ending, returns to speech_active
  const resumed = stepEndpointing(state, 0.04, 1500, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(resumed.action, 'none')
  assert.equal(resumed.nextState.phase, 'speech_active')
  assert.equal(resumed.nextState.trailingSilenceMs, 0)
})

test('brief noise spike (< minSpeechDurationMs) is discarded as silence', () => {
  let state = createInitialEndpointingState()
  state = stepEndpointing(state, 0.05, 100, DEFAULT_ENDPOINTING_CONFIG).nextState
  const start = stepEndpointing(state, 0.05, 170, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(start.action, 'start_capture')
  state = start.nextState

  // Drops to silence immediately without sustained speech (>= 180ms)
  const step = stepEndpointing(state, 0.001, 1400, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'discard_silence')
  assert.equal(step.nextState.isCapturing, false)
})

test('maxUtteranceMs forces finalization on long continuous speech', () => {
  let state = createInitialEndpointingState()
  state = stepEndpointing(state, 0.05, 1000, DEFAULT_ENDPOINTING_CONFIG).nextState
  const start = stepEndpointing(state, 0.05, 1070, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(start.action, 'start_capture')
  state = start.nextState

  const step = stepEndpointing(
    state,
    0.05,
    1000 + DEFAULT_ENDPOINTING_CONFIG.maxUtteranceMs,
    DEFAULT_ENDPOINTING_CONFIG
  )
  assert.equal(step.action, 'finalize_utterance')
})
