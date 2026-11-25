/**
 * Bounded PCM pre-roll ring buffer and 16-bit mono WAV encoder (Phase 6E.4).
 *
 * Ensures initial consonants and short first words are preserved before
 * speech-onset acceptance, while guaranteeing every finalized upload is an
 * independently decodable RIFF/WAVE payload with zero stale audio bleed.
 */

export class PreRollRingBuffer {
  private readonly buffer: Float32Array
  private writeIndex = 0
  private count = 0

  constructor(maxSamples: number) {
    this.buffer = new Float32Array(Math.max(1, maxSamples))
  }

  push(samples: Float32Array): void {
    const cap = this.buffer.length
    for (let i = 0; i < samples.length; i++) {
      this.buffer[this.writeIndex] = samples[i]
      this.writeIndex = (this.writeIndex + 1) % cap
      if (this.count < cap) {
        this.count += 1
      }
    }
  }

  drain(): Float32Array {
    if (this.count === 0) {
      return new Float32Array(0)
    }
    const out = new Float32Array(this.count)
    const cap = this.buffer.length
    const start = (this.writeIndex - this.count + cap) % cap
    for (let i = 0; i < this.count; i++) {
      out[i] = this.buffer[(start + i) % cap]
    }
    this.clear()
    return out
  }

  clear(): void {
    this.writeIndex = 0
    this.count = 0
  }

  get length(): number {
    return this.count
  }
}

export function encodeMonoWav16BitBytes(
  chunks: Float32Array[],
  sampleRate: number
): Uint8Array {
  let totalSamples = 0
  for (const c of chunks) {
    totalSamples += c.length
  }

  const dataBytes = totalSamples * 2
  const buffer = new ArrayBuffer(44 + dataBytes)
  const view = new DataView(buffer)

  const writeAscii = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i++) {
      view.setUint8(offset + i, str.charCodeAt(i))
    }
  }

  writeAscii(0, 'RIFF')
  view.setUint32(4, 36 + dataBytes, true)
  writeAscii(8, 'WAVE')
  writeAscii(12, 'fmt ')
  view.setUint32(16, 16, true) // PCM chunk size
  view.setUint16(20, 1, true) // PCM format
  view.setUint16(22, 1, true) // Mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true) // Byte rate
  view.setUint16(32, 2, true) // Block align
  view.setUint16(34, 16, true) // Bits per sample
  writeAscii(36, 'data')
  view.setUint32(40, dataBytes, true)

  let offset = 44
  for (const chunk of chunks) {
    for (let i = 0; i < chunk.length; i++) {
      const s = Math.max(-1, Math.min(1, chunk[i]))
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true)
      offset += 2
    }
  }

  return new Uint8Array(buffer)
}

export function encodeMonoWav16BitBlob(
  chunks: Float32Array[],
  sampleRate: number
): Blob {
  const bytes = encodeMonoWav16BitBytes(chunks, sampleRate)
  const copy = new Uint8Array(bytes.byteLength)
  copy.set(bytes)
  return new Blob([copy.buffer], { type: 'audio/wav' })
}

/**
 * Lightweight autocorrelation pitch estimator for voiced speech (80 Hz - 350 Hz).
 * Returns normalized pitch in [0, 1] when voiced, or null for silence/noise/unvoiced.
 */
export function estimatePitchNormalized(
  samples: Float32Array,
  sampleRate: number,
  rms: number
): number | null {
  if (rms < 0.015 || samples.length < 512 || sampleRate <= 0) {
    return null
  }
  const minLag = Math.floor(sampleRate / 350)
  const maxLag = Math.min(Math.floor(sampleRate / 80), Math.floor(samples.length / 2))
  if (maxLag <= minLag) return null

  let bestLag = -1
  let bestCorr = 0
  const n = samples.length - maxLag

  for (let lag = minLag; lag <= maxLag; lag++) {
    let num = 0
    let denA = 0
    let denB = 0
    for (let i = 0; i < n; i++) {
      const a = samples[i]
      const b = samples[i + lag]
      num += a * b
      denA += a * a
      denB += b * b
    }
    const denom = Math.sqrt(denA * denB)
    if (denom > 0) {
      const corr = num / denom
      if (corr > bestCorr) {
        bestCorr = corr
        bestLag = lag
      }
    }
  }

  if (bestLag <= 0 || bestCorr < 0.45) {
    return null
  }
  const hz = sampleRate / bestLag
  return Math.max(0, Math.min(1, (hz - 80) / (350 - 80)))
}
