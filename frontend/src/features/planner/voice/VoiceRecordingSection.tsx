/**
 * VoiceRecordingSection Component (Phase 4B.2)
 *
 * Implements:
 * - Start recording, Stop & Transcribe, Cancel buttons.
 * - Recording timer & visible pulsing status indicator.
 * - Audio format detection and compatibility checking.
 * - Transcribing spinner state.
 * - Editable recognized text with immutable original text preservation.
 * - "Confirm transcript", "Reset edits", "Record again", and "Discard" actions.
 * - In-memory correction provenance (originalText vs draftText vs reviewedText).
 * - "Transcript reviewed" local confirmation state (with clear "does not save activity" disclaimer).
 * - Discard / Clear transcript actions.
 * - Request correlation & household isolation (cancels uploads on unmount or household change).
 */

import React, { useState, useEffect, useRef, useCallback } from 'react'
import { useAudioRecorder } from './useAudioRecorder'
import { transcribeAudio } from '../../../api/assistant'
import { ApiError } from '../../../api/client'
import {
  createReviewState,
  updateDraftText,
  resetDraftToOriginal,
  confirmReview,
  markAsSubmitted,
  MAX_TRANSCRIPT_INPUT_CHARS,
  type TranscriptReviewState,
  type ReviewDestination,
} from './transcriptReviewModel'
import './VoiceRecordingSection.css'

export interface PendingClarificationTarget {
  workflowId: string
  clarificationId: string
  revision: number
  question: string
}

interface VoiceRecordingSectionProps {
  householdId: string
  onTranscriptReviewed?: (reviewedState: TranscriptReviewState) => void
  onSubmitToAssistant?: (reviewedText: string) => Promise<boolean>
  onSubmitAnswer?: (
    reviewedText: string,
    target: { workflowId: string; clarificationId: string; revision: number }
  ) => Promise<boolean>
  isAssistantBusy?: boolean
  pendingClarification?: PendingClarificationTarget | null
  onRecordingStateChange?: (isRecording: boolean) => void
}

function formatDuration(totalSeconds: number): string {
  const mins = Math.floor(totalSeconds / 60)
  const secs = totalSeconds % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

export const VoiceRecordingSection: React.FC<VoiceRecordingSectionProps> = ({
  householdId,
  onTranscriptReviewed,
  onSubmitToAssistant,
  onSubmitAnswer,
  isAssistantBusy = false,
  pendingClarification = null,
  onRecordingStateChange,
}) => {
  const [isTranscribing, setIsTranscribing] = useState(false)
  const [isSubmittingToAssistant, setIsSubmittingToAssistant] = useState(false)
  const [transcriptionError, setTranscriptionError] = useState<string | null>(null)
  const [validationError, setValidationError] = useState<string | null>(null)
  const [reviewState, setReviewState] = useState<TranscriptReviewState | null>(null)
  const [isNoSpeech, setIsNoSpeech] = useState(false)
  const [showOriginalDisclosure, setShowOriginalDisclosure] = useState(false)

  const activeUploadAbortCtrl = useRef<AbortController | null>(null)
  const currentHouseholdIdRef = useRef(householdId)
  const currentGenerationIdRef = useRef<string>(crypto.randomUUID())
  const textareaRef = useRef<HTMLTextAreaElement | null>(null)

  // Determine current active target
  const currentDestination: ReviewDestination = pendingClarification
    ? {
        type: 'clarification',
        workflowId: pendingClarification.workflowId,
        clarificationId: pendingClarification.clarificationId,
        expectedRevision: pendingClarification.revision,
        question: pendingClarification.question,
      }
    : { type: 'new_request' }

  // Check if review confirmation destination matches current active target
  const isDestinationStale =
    Boolean(reviewState?.isConfirmed) &&
    (() => {
      if (!reviewState?.destination) return true
      if (reviewState.destination.type !== currentDestination.type) return true
      if (reviewState.destination.type === 'clarification') {
        const dest = reviewState.destination
        return (
          dest.workflowId !== pendingClarification?.workflowId ||
          dest.clarificationId !== pendingClarification?.clarificationId ||
          dest.expectedRevision !== pendingClarification?.revision
        )
      }
      return false
    })()

  // Household change isolation: abort active upload, clear review & transcript state
  useEffect(() => {
    if (currentHouseholdIdRef.current !== householdId) {
      if (activeUploadAbortCtrl.current) {
        activeUploadAbortCtrl.current.abort()
        activeUploadAbortCtrl.current = null
      }
      currentHouseholdIdRef.current = householdId
      currentGenerationIdRef.current = crypto.randomUUID()
      setReviewState(null)
      setIsNoSpeech(false)
      setTranscriptionError(null)
      setValidationError(null)
      setIsTranscribing(false)
      setIsSubmittingToAssistant(false)
      setShowOriginalDisclosure(false)
    }
  }, [householdId])

  // Teardown on unmount
  useEffect(() => {
    return () => {
      if (activeUploadAbortCtrl.current) {
        activeUploadAbortCtrl.current.abort()
        activeUploadAbortCtrl.current = null
      }
    }
  }, [])

  const handleRecordingComplete = useCallback(
    async (blob: Blob, format: { extension: string }) => {
      if (activeUploadAbortCtrl.current) {
        activeUploadAbortCtrl.current.abort()
      }
      const abortCtrl = new AbortController()
      activeUploadAbortCtrl.current = abortCtrl

      const requestHouseholdId = currentHouseholdIdRef.current
      const requestGenerationId = currentGenerationIdRef.current
      setIsTranscribing(true)
      setTranscriptionError(null)
      setValidationError(null)
      setIsNoSpeech(false)

      try {
        const filename = `recording.${format.extension || 'webm'}`
        const result = await transcribeAudio(
          requestHouseholdId,
          blob,
          filename,
          abortCtrl.signal
        )

        // Ignore response if household changed, unmounted, or aborted
        if (
          abortCtrl.signal.aborted ||
          currentHouseholdIdRef.current !== requestHouseholdId ||
          currentGenerationIdRef.current !== requestGenerationId
        ) {
          return
        }

        if (result.outcome === 'no_speech' || !result.text.trim()) {
          setIsNoSpeech(true)
          setReviewState(null)
        } else {
          setIsNoSpeech(false)
          const newReview = createReviewState(
            result.request_id,
            result.text,
            result.audio_duration_seconds,
            requestGenerationId
          )
          setReviewState(newReview)
        }
      } catch (err: unknown) {
        if (abortCtrl.signal.aborted) {
          return
        }

        let userMsg = 'Transcription failed. Please try again.'
        if (err instanceof ApiError) {
          if (err.isTimeout) {
            userMsg = 'Transcription timed out. Please retry with a shorter recording.'
          } else if (err.isNetworkError) {
            userMsg = 'Network error connecting to transcription service.'
          } else if (err.status === 413) {
            userMsg = 'Audio recording exceeds maximum file size. Please speak for a shorter duration.'
          } else if (err.status === 415) {
            userMsg = 'Unsupported audio format generated by your browser.'
          } else if (err.status === 422) {
            userMsg = 'Audio recording was corrupt or could not be decoded.'
          } else if (err.status === 503) {
            if (err.code === 'SPEECH_PROVIDER_BUSY') {
              userMsg = 'Transcription service is currently busy. Please retry in a few moments.'
            } else {
              userMsg = 'Local Whisper speech service is unavailable. Please check that whisper-server is running.'
            }
          } else if (err.status === 504) {
            userMsg = 'Speech processing timed out on the server.'
          } else if (err.status === 401 || err.status === 403 || err.status === 404) {
            userMsg = 'Authorization error. Please verify your session and household access.'
          } else if (err.message) {
            userMsg = err.message
          }
        } else if (err instanceof Error) {
          userMsg = err.message
        }

        setTranscriptionError(userMsg)
      } finally {
        if (activeUploadAbortCtrl.current === abortCtrl) {
          activeUploadAbortCtrl.current = null
        }
        setIsTranscribing(false)
      }
    },
    []
  )

  const {
    state: recorderState,
    elapsedSeconds,
    error: recorderError,
    supportedFormat,
    startRecording,
    stopAndFinalize,
    cancelRecording,
    clearError: clearRecorderError,
  } = useAudioRecorder(undefined, handleRecordingComplete)

  // Notify parent component of recording state changes for microphone/speaker mutual exclusion
  useEffect(() => {
    if (onRecordingStateChange) {
      onRecordingStateChange(recorderState === 'recording' || recorderState === 'requesting_permission')
    }
  }, [recorderState, onRecordingStateChange])

  // Household change isolation: cancel active recorder when household changes
  useEffect(() => {
    if (currentHouseholdIdRef.current !== householdId) {
      cancelRecording()
    }
  }, [householdId, cancelRecording])

  const handleStart = async () => {
    // New recording generation invalidates previous review and async responses
    currentGenerationIdRef.current = crypto.randomUUID()
    setReviewState(null)
    setIsNoSpeech(false)
    setTranscriptionError(null)
    setValidationError(null)
    setShowOriginalDisclosure(false)
    clearRecorderError()
    await startRecording()
  }

  const handleCancel = () => {
    cancelRecording()
    if (activeUploadAbortCtrl.current) {
      activeUploadAbortCtrl.current.abort()
      activeUploadAbortCtrl.current = null
    }
    setIsTranscribing(false)
  }

  const handleDraftChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    if (!reviewState) return
    setValidationError(null)
    const updated = updateDraftText(reviewState, e.target.value)
    setReviewState(updated)
  }

  const handleResetEdits = () => {
    if (!reviewState) return
    setValidationError(null)
    const reset = resetDraftToOriginal(reviewState)
    setReviewState(reset)
    if (textareaRef.current) {
      textareaRef.current.focus()
    }
  }

  const handleConfirmReview = () => {
    if (!reviewState) return
    const { state: confirmedState, error } = confirmReview(reviewState, currentDestination)
    if (error) {
      setValidationError(error)
      return
    }
    setValidationError(null)
    setReviewState(confirmedState)

    if (onTranscriptReviewed) {
      onTranscriptReviewed(confirmedState)
    }
  }

  const handleSendToAssistant = async () => {
    if (!reviewState || !reviewState.isConfirmed || !reviewState.reviewedText) {
      return
    }

    if (isDestinationStale) {
      setValidationError(
        'The pending assistant question or context changed since you confirmed this transcript. Please re-confirm your transcript before sending.'
      )
      return
    }

    const textToSend = reviewState.reviewedText
    setIsSubmittingToAssistant(true)
    setValidationError(null)

    try {
      let success = false
      if (reviewState.destination?.type === 'clarification') {
        if (!onSubmitAnswer) {
          setValidationError('No answer submission handler is available.')
          return
        }
        success = await onSubmitAnswer(textToSend, {
          workflowId: reviewState.destination.workflowId,
          clarificationId: reviewState.destination.clarificationId,
          revision: reviewState.destination.expectedRevision,
        })
      } else {
        if (!onSubmitToAssistant) {
          setValidationError('No assistant submission handler is available.')
          return
        }
        success = await onSubmitToAssistant(textToSend)
      }

      if (success) {
        setReviewState((prev) => (prev ? markAsSubmitted(prev) : null))
      }
    } catch (err: unknown) {
      setValidationError(err instanceof Error ? err.message : 'Failed to submit speech to assistant.')
    } finally {
      setIsSubmittingToAssistant(false)
    }
  }

  const handleDiscard = () => {
    if (activeUploadAbortCtrl.current) {
      activeUploadAbortCtrl.current.abort()
      activeUploadAbortCtrl.current = null
    }
    currentGenerationIdRef.current = crypto.randomUUID()
    setReviewState(null)
    setIsNoSpeech(false)
    setTranscriptionError(null)
    setValidationError(null)
    setShowOriginalDisclosure(false)
  }

  const isBusy =
    isAssistantBusy ||
    isTranscribing ||
    isSubmittingToAssistant ||
    recorderState === 'recording' ||
    recorderState === 'requesting_permission'

  return (
    <div className="voice-recording-section" aria-label="Voice input">
      <div className="voice-section-header">
        <h4 className="voice-title">Voice Recording (Review & Correction)</h4>
        {supportedFormat && (
          <span
            className="voice-format-badge"
            title={`Recording container: ${supportedFormat.mimeType || 'browser default'}`}
          >
            {supportedFormat.extension.toUpperCase()}
          </span>
        )}
      </div>

      {/* Format unsupported alert */}
      {!supportedFormat && (
        <div className="voice-alert voice-alert-warning" role="alert">
          Your browser does not support compatible MediaRecorder audio formats. Typed assistant remains fully available.
        </div>
      )}

      {/* Active Recording State */}
      {recorderState === 'recording' && (
        <div className="voice-recording-active-panel">
          <div className="voice-recording-indicator">
            <span className="voice-pulse-dot" aria-hidden="true" />
            <span className="voice-timer" aria-live="off">
              {formatDuration(elapsedSeconds)}
            </span>
            <span className="voice-status-text">Recording... (Max 2:00)</span>
          </div>
          <div className="voice-controls-row">
            <button
              type="button"
              className="voice-btn voice-btn-primary"
              onClick={stopAndFinalize}
              aria-label="Stop recording and transcribe"
            >
              Stop & Transcribe
            </button>
            <button
              type="button"
              className="voice-btn voice-btn-secondary"
              onClick={handleCancel}
              aria-label="Cancel recording"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Requesting Permission State */}
      {recorderState === 'requesting_permission' && (
        <div className="voice-status-banner">
          <span className="voice-spinner" aria-hidden="true" />
          <span>Requesting microphone permission...</span>
          <button type="button" className="voice-btn-link" onClick={handleCancel}>
            Cancel
          </button>
        </div>
      )}

      {/* Transcribing State */}
      {isTranscribing && (
        <div className="voice-status-banner" role="status">
          <span className="voice-spinner" aria-hidden="true" />
          <span>Normalizing audio and running local Whisper transcription...</span>
          <button type="button" className="voice-btn-link" onClick={handleCancel}>
            Cancel
          </button>
        </div>
      )}

      {/* Idle / Ready Controls (when no transcript review is active) */}
      {recorderState === 'idle' && !isTranscribing && !reviewState && !isNoSpeech && (
        <div className="voice-idle-row">
          <button
            type="button"
            className="voice-btn voice-btn-record"
            onClick={handleStart}
            disabled={!supportedFormat || isAssistantBusy}
            aria-label="Record voice note"
          >
            <span className="voice-mic-icon" aria-hidden="true">
              🎙
            </span>
            Record Voice Note
          </button>
          <span className="voice-idle-hint">
            Records one English message. Review and edit transcription before confirming.
          </span>
        </div>
      )}

      {/* Errors: Recording or Provider Failure */}
      {(recorderError || transcriptionError) && (
        <div className="voice-alert voice-alert-error" role="alert">
          <div className="voice-alert-content">
            <strong>Error: </strong>
            <span>{recorderError || transcriptionError}</span>
          </div>
          <div className="voice-alert-actions">
            <button
              type="button"
              className="voice-btn-small"
              onClick={handleStart}
              disabled={!supportedFormat || isAssistantBusy}
            >
              Try Again
            </button>
            <button
              type="button"
              className="voice-btn-small-subtle"
              onClick={() => {
                clearRecorderError()
                setTranscriptionError(null)
              }}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* No Speech Detected Card */}
      {isNoSpeech && !isTranscribing && recorderState === 'idle' && (
        <div className="voice-transcript-card" aria-label="No speech detected">
          <div className="voice-transcript-header">
            <span className="voice-transcript-label">No Speech Detected</span>
            <button
              type="button"
              className="voice-btn-link-subtle"
              onClick={handleDiscard}
              aria-label="Dismiss message"
            >
              Dismiss
            </button>
          </div>
          <div className="voice-no-speech-box">
            <p className="voice-no-speech-text">
              No audible speech was detected in your recording. Please check your microphone or speak louder.
            </p>
            <div className="voice-actions-row">
              <button
                type="button"
                className="voice-btn voice-btn-record voice-btn-sm"
                onClick={handleStart}
                disabled={isBusy}
              >
                Record Again
              </button>
              <button
                type="button"
                className="voice-btn voice-btn-secondary voice-btn-sm"
                onClick={handleDiscard}
              >
                Discard
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Transcript Review Card (Phase 4B.2) */}
      {reviewState && !isTranscribing && (
        <div className="voice-review-card" aria-label="Review transcript">
          <div className="voice-review-header">
            <div className="voice-review-title-group">
              <span className="voice-review-label">Review Transcription</span>
              {reviewState.isEdited && (
                <span className="voice-edited-pill" title="Text has been edited from initial recognition">
                  Edited
                </span>
              )}
              {reviewState.isConfirmed && (
                <span className="voice-confirmed-pill" role="status">
                  ✓ Confirmed
                </span>
              )}
            </div>
            <span className="voice-duration-meta">
              Duration: {reviewState.audioDurationSeconds.toFixed(1)}s
            </span>
          </div>

          {/* Pending Clarification Context Notice */}
          {pendingClarification && (
            <div className="voice-clarification-target-banner" role="region" aria-label="Answering Clarification">
              <span className="voice-clarification-target-badge">Answering Clarification</span>
              <span className="voice-clarification-target-question">&ldquo;{pendingClarification.question}&rdquo;</span>
            </div>
          )}

          <p className="voice-review-instruction">
            Review and correct any speech recognition mistakes below before confirming. Pay special attention to names, dates, times, quantities, and negation.
          </p>

          {/* Recognition Safeguard Warnings (Phase 4B.3) */}
          {reviewState.warnings.length > 0 && (
            <div className="voice-safeguard-warning" role="alert">
              <span className="voice-safeguard-icon" aria-hidden="true">⚠️</span>
              <div className="voice-safeguard-content">
                <strong>Attention:</strong>
                {reviewState.warnings.map((w) => (
                  <span key={w.code} className="voice-safeguard-msg">
                    {w.message}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Validation Error Message */}
          {validationError && (
            <div className="voice-inline-error" role="alert">
              {validationError}
            </div>
          )}

          {/* Editable Textarea */}
          <div className="voice-textarea-wrapper">
            <label htmlFor="voice-transcript-editor" className="sr-only">
              Editable transcript text
            </label>
            <textarea
              id="voice-transcript-editor"
              ref={textareaRef}
              className={`voice-review-textarea ${reviewState.isConfirmed ? 'is-confirmed' : ''}`}
              value={reviewState.draftText}
              onChange={handleDraftChange}
              maxLength={MAX_TRANSCRIPT_INPUT_CHARS}
              rows={3}
              placeholder="Edit recognized text here..."
              disabled={isBusy}
            />
            <div className="voice-char-counter">
              {reviewState.draftText.length} / {MAX_TRANSCRIPT_INPUT_CHARS}
            </div>
          </div>

          {/* Compact Original Text Disclosure */}
          {reviewState.isEdited && (
            <div className="voice-original-disclosure">
              <button
                type="button"
                className="voice-disclosure-toggle"
                onClick={() => setShowOriginalDisclosure((prev) => !prev)}
                aria-expanded={showOriginalDisclosure}
              >
                {showOriginalDisclosure ? 'Hide Original Recognition ▲' : 'Show Original Recognition ▼'}
              </button>
              {showOriginalDisclosure && (
                <blockquote className="voice-original-quote">
                  "{reviewState.originalText}"
                </blockquote>
              )}
            </div>
          )}

          {/* Confirmed Notice & Disclaimer */}
          {reviewState.isConfirmed ? (
            <div className="voice-reviewed-confirmation-box" role="status">
              <div className="voice-confirmed-icon">✓</div>
              <div className="voice-confirmed-text-group">
                <div className="voice-confirmed-headline">
                  <strong>Transcript Confirmed:</strong>
                  {reviewState.destination?.type === 'clarification' ? (
                    <span className="voice-dest-badge voice-dest-clarification">Clarification Answer</span>
                  ) : (
                    <span className="voice-dest-badge voice-dest-request">New Request</span>
                  )}
                  {reviewState.isSubmitted && (
                    <span className="voice-sent-badge">
                      {reviewState.destination?.type === 'clarification' ? 'Answer Submitted' : 'Sent to Assistant'}
                    </span>
                  )}
                </div>
                <span>&ldquo;{reviewState.reviewedText}&rdquo;</span>
                <span className="voice-non-approval-notice">
                  Reviewing speech confirms your wording only. Any proposed activity changes will appear above for your explicit review and save.
                </span>
              </div>
            </div>
          ) : (
            <div className="voice-review-disclaimer">
              Confirming this transcript does not save an activity or trigger actions.
            </div>
          )}

          {/* Stale destination / question changed warning */}
          {reviewState.isConfirmed && isDestinationStale && (
            <div className="voice-alert voice-alert-warning" role="alert">
              The pending question or assistant state has changed since this transcript was confirmed. Please re-confirm your transcript to direct it to the updated question or request.
            </div>
          )}

          {/* Review Actions */}
          <div className="voice-review-actions-row">
            {!reviewState.isConfirmed ? (
              <button
                type="button"
                className="voice-btn voice-btn-confirm"
                onClick={handleConfirmReview}
                disabled={isBusy || !reviewState.draftText.trim()}
              >
                Confirm Transcript
              </button>
            ) : (
              <>
                <button
                  type="button"
                  className="voice-btn voice-btn-send"
                  onClick={handleSendToAssistant}
                  disabled={
                    isBusy ||
                    reviewState.isSubmitted ||
                    isDestinationStale ||
                    (reviewState.destination?.type === 'clarification' ? !onSubmitAnswer : !onSubmitToAssistant)
                  }
                  aria-label={
                    reviewState.destination?.type === 'clarification'
                      ? 'Send answer to clarification'
                      : 'Send confirmed speech to assistant'
                  }
                >
                  {isSubmittingToAssistant ? (
                    <>
                      <span className="voice-spinner" aria-hidden="true" />
                      {reviewState.destination?.type === 'clarification' ? 'Submitting Answer...' : 'Interpreting...'}
                    </>
                  ) : reviewState.isSubmitted ? (
                    reviewState.destination?.type === 'clarification' ? 'Answer Submitted ✓' : 'Sent to Assistant ✓'
                  ) : reviewState.destination?.type === 'clarification' ? (
                    'Send Answer'
                  ) : (
                    'Send to Assistant'
                  )}
                </button>

                <button
                  type="button"
                  className="voice-btn voice-btn-subtle"
                  onClick={() => {
                    if (textareaRef.current) {
                      textareaRef.current.focus()
                    }
                  }}
                  disabled={isBusy}
                >
                  Edit Further
                </button>
              </>
            )}

            {reviewState.isEdited && (
              <button
                type="button"
                className="voice-btn voice-btn-secondary"
                onClick={handleResetEdits}
                disabled={isBusy}
              >
                Reset Edits
              </button>
            )}

            <button
              type="button"
              className="voice-btn voice-btn-secondary"
              onClick={handleStart}
              disabled={isBusy}
            >
              Record Again
            </button>

            <button
              type="button"
              className="voice-btn voice-btn-discard"
              onClick={handleDiscard}
              disabled={isBusy}
            >
              Discard
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
