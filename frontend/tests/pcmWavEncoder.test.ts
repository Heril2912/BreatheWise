import test from 'node:test'
import assert from 'node:assert/strict'
import {
  encodeMonoWav16BitBytes,
  PreRollRingBuffer,
} from '../src/features/planner/voice/pcmWavEncoder.ts'

test('PreRollRingBuffer retains bounded trailing samples and clears cleanly', () => {
  const ring = new PreRollRingBuffer(4)
  ring.push(new Float32Array([0.1, 0.2, 0.3]))
  ring.push(new Float32Array([0.4, 0.5, 0.6]))

  assert.equal(ring.length, 4)
  const drained = ring.drain()
  assert.deepEqual(
    Array.from(drained).map((v) => Number(v.toFixed(1))),
    [0.3, 0.4, 0.5, 0.6]
  )
  // Draining clears buffer so separate utterances never share old audio
  assert.equal(ring.length, 0)
  assert.equal(ring.drain().length, 0)
})

test('encodeMonoWav16BitBytes writes valid RIFF/WAVE header and bounded payload', () => {
  const wav = encodeMonoWav16BitBytes(
    [new Float32Array([0, 0.5]), new Float32Array([-0.5, 1])],
    16000
  )
  assert.equal(wav.length, 44 + 4 * 2)
  const ascii = (start: number, len: number) =>
    String.fromCharCode(...wav.slice(start, start + len))
  assert.equal(ascii(0, 4), 'RIFF')
  assert.equal(ascii(8, 4), 'WAVE')
  assert.equal(ascii(12, 4), 'fmt ')
  assert.equal(ascii(36, 4), 'data')
})
