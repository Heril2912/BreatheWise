import test from 'node:test'
import assert from 'node:assert/strict'
import {
  createInitialEndpointingState,
  DEFAULT_ENDPOINTING_CONFIG,
  stepEndpointing,
} from '../src/features/planner/voice/utteranceEndpointing.ts'

test('speech onset -> short reply ("yes") -> pause finalizes once', () => {
  let state = createInitialEndpointingState()

  // Silence before speech
  let step = stepEndpointing(state, 0.002, 100, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
  state = step.nextState

  // Speech onset
  step = stepEndpointing(state, 0.05, 200, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'start_capture')
  state = step.nextState

  // Short reply continues for 220ms (> 180ms minSpeechDurationMs)
  step = stepEndpointing(state, 0.04, 420, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
  state = step.nextState

  // Brief pause (400ms < 900ms) does not finalize yet
  step = stepEndpointing(state, 0.002, 820, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
  state = step.nextState

  // Trailing silence >= 900ms finalizes once
  step = stepEndpointing(state, 0.002, 1350, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'finalize_utterance')
  state = step.nextState

  // Subsequent ticks do not emit duplicate finalization
  step = stepEndpointing(state, 0.002, 1500, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'none')
})

test('brief noise spike (< minSpeechDurationMs) is discarded as silence', () => {
  let state = createInitialEndpointingState()
  let step = stepEndpointing(state, 0.05, 100, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'start_capture')
  state = step.nextState

  // Immediately drops to silence without sustained speech
  step = stepEndpointing(state, 0.001, 1050, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'discard_silence')
  assert.equal(step.nextState.isCapturing, false)
})

test('maxUtteranceMs forces finalization on long continuous speech', () => {
  let state = createInitialEndpointingState()
  let step = stepEndpointing(state, 0.05, 1000, DEFAULT_ENDPOINTING_CONFIG)
  assert.equal(step.action, 'start_capture')
  state = step.nextState

  step = stepEndpointing(
    state,
    0.05,
    1000 + DEFAULT_ENDPOINTING_CONFIG.maxUtteranceMs,
    DEFAULT_ENDPOINTING_CONFIG
  )
  assert.equal(step.action, 'finalize_utterance')
})
