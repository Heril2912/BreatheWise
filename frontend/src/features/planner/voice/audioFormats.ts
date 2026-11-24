/**
 * Audio container and MIME type compatibility utilities for browser recording (Phase 4A.3).
 *
 * Checks MediaRecorder.isTypeSupported against the backend allowlist:
 * - audio/webm;codecs=opus (WebM)
 * - audio/webm
 * - audio/mp4;codecs=mp4a.40.2 (MP4 / M4A on Safari)
 * - audio/mp4
 * - audio/ogg;codecs=opus
 * - audio/ogg
 * - audio/wav
 */

export interface SupportedAudioFormat {
  mimeType: string
  extension: string
}

// Candidates ordered by browser efficiency and Opus audio quality
const CANDIDATE_FORMATS: SupportedAudioFormat[] = [
  { mimeType: 'audio/webm;codecs=opus', extension: 'webm' },
  { mimeType: 'audio/webm', extension: 'webm' },
  { mimeType: 'audio/mp4', extension: 'mp4' },
  { mimeType: 'audio/ogg;codecs=opus', extension: 'ogg' },
  { mimeType: 'audio/ogg', extension: 'ogg' },
  { mimeType: 'audio/wav', extension: 'wav' },
]

export function getSupportedAudioFormat(): SupportedAudioFormat | null {
  if (typeof window === 'undefined' || typeof MediaRecorder === 'undefined') {
    return null
  }

  if (typeof MediaRecorder.isTypeSupported !== 'function') {
    // MediaRecorder exists without isTypeSupported (older engine)
    return { mimeType: '', extension: 'wav' }
  }

  for (const candidate of CANDIDATE_FORMATS) {
    try {
      if (MediaRecorder.isTypeSupported(candidate.mimeType)) {
        return candidate
      }
    } catch {
      // Continue checking next candidate
    }
  }

  return null
}
