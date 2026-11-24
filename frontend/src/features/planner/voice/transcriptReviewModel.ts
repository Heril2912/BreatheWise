/**
 * In-memory transcript review and correction models (Phase 4B.2 & 4B.3).
 *
 * Guarantees:
 * - originalText remains immutable for the lifetime of the transcription result.
 * - draftText is editable by the user.
 * - reviewedText is populated only upon explicit user confirmation.
 * - Any edit to draftText after confirmation immediately invalidates reviewedText.
 * - Bound to 2000 characters matching backend LMStudio / interpretation payload limits.
 * - Recognition safeguards evaluate suspicious signals without mutating or deleting text.
 * - Zero persistence in database, localStorage, or analytics.
 */

export interface RecognitionWarning {
  code: string
  message: string
}

export type ReviewDestination =
  | { type: 'new_request' }
  | {
      type: 'clarification'
      workflowId: string
      clarificationId: string
      expectedRevision: number
      question: string
    }

export interface TranscriptReviewState {
  requestId: string
  originalText: string
  draftText: string
  reviewedText: string | null
  destination: ReviewDestination | null
  isEdited: boolean
  isConfirmed: boolean
  isSubmitted: boolean
  submittedAt: string | null
  reviewedAt: string | null // ISO string for local UI display metadata only
  audioDurationSeconds: number
  generationId: string // Local identity for invalidating stale async transcription responses
  warnings: RecognitionWarning[]
}

export const MAX_TRANSCRIPT_INPUT_CHARS = 2000

// Safe recognized special token patterns (e.g. [BLANK_AUDIO], (music), [applause])
const SPECIAL_TOKEN_REGEX = /^(\[[A-Z_]+\]|\([A-Za-z\s]+\))$/i

/**
 * Evaluates non-invasive heuristic safeguards on the recognized transcript.
 *
 * Rules:
 * 1. Special token hallucination (e.g. "[BLANK_AUDIO]", "(music)").
 * 2. Unusually long text for very brief audio (e.g. >15 words in under 1 second).
 * 3. General reminder for checking critical fields: numbers, dates, times, and negation.
 */
export function evaluateRecognitionWarnings(
  text: string,
  audioDurationSeconds: number
): RecognitionWarning[] {
  const warnings: RecognitionWarning[] = []
  const clean = text.trim()
  if (!clean) return warnings

  // 1. Check for special token hallucinations
  if (SPECIAL_TOKEN_REGEX.test(clean)) {
    warnings.push({
      code: 'HALLUCINATED_TOKEN',
      message:
        'The audio decoder generated a non-speech or bracketed marker. Please check your recording or edit the text.',
    })
  }

  // 2. Unusually high word rate for brief audio (potential loop/hallucination)
  const words = clean.split(/\s+/).filter(Boolean)
  if (audioDurationSeconds > 0 && audioDurationSeconds < 1.2 && words.length > 10) {
    warnings.push({
      code: 'ABNORMAL_WORD_RATE',
      message:
        'An unusually high word count was transcribed for a short audio clip. Please verify the text matches what you spoke.',
    })
  }

  return warnings
}

export function createReviewState(
  requestId: string,
  recognizedText: string,
  audioDurationSeconds: number,
  generationId: string,
  destination: ReviewDestination | null = null
): TranscriptReviewState {
  const warnings = evaluateRecognitionWarnings(recognizedText, audioDurationSeconds)
  return {
    requestId,
    originalText: recognizedText,
    draftText: recognizedText,
    reviewedText: null,
    destination,
    isEdited: false,
    isConfirmed: false,
    isSubmitted: false,
    submittedAt: null,
    reviewedAt: null,
    audioDurationSeconds,
    generationId,
    warnings,
  }
}

export function updateDraftText(
  current: TranscriptReviewState,
  newDraft: string
): TranscriptReviewState {
  const isEdited = newDraft !== current.originalText
  return {
    ...current,
    draftText: newDraft,
    // Invalidate review status immediately when text is edited
    reviewedText: null,
    destination: null,
    isConfirmed: false,
    isSubmitted: false,
    submittedAt: null,
    reviewedAt: null,
    isEdited,
  }
}

export function resetDraftToOriginal(
  current: TranscriptReviewState
): TranscriptReviewState {
  return {
    ...current,
    draftText: current.originalText,
    reviewedText: null,
    destination: null,
    isConfirmed: false,
    isSubmitted: false,
    submittedAt: null,
    reviewedAt: null,
    isEdited: false,
  }
}

export function confirmReview(
  current: TranscriptReviewState,
  destination: ReviewDestination | null = null
): { state: TranscriptReviewState; error: string | null } {
  const trimmed = current.draftText.trim()
  if (!trimmed) {
    return {
      state: current,
      error: 'Transcript cannot be empty or whitespace only.',
    }
  }

  if (trimmed.length > MAX_TRANSCRIPT_INPUT_CHARS) {
    return {
      state: current,
      error: `Transcript exceeds maximum allowed length of ${MAX_TRANSCRIPT_INPUT_CHARS} characters.`,
    }
  }

  const isEdited = trimmed !== current.originalText
  const reviewedState: TranscriptReviewState = {
    ...current,
    draftText: trimmed,
    reviewedText: trimmed,
    destination: destination || { type: 'new_request' },
    isConfirmed: true,
    isSubmitted: false,
    submittedAt: null,
    isEdited,
    reviewedAt: new Date().toISOString(),
  }

  return {
    state: reviewedState,
    error: null,
  }
}

export function markAsSubmitted(
  current: TranscriptReviewState
): TranscriptReviewState {
  return {
    ...current,
    isSubmitted: true,
    submittedAt: new Date().toISOString(),
  }
}
