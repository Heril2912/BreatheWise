import { useState, useEffect, useRef, useCallback, type FormEvent } from 'react'
import {
  interpretText,
  replyToClarification,
  applyProposal,
  rejectProposal,
  listHouseholdActivities,
  reopenActivity,
  manualCreateActivity,
  getCurrentConversation,
  resetConversation,
  type AssistantInterpretationResponse,
  type ProposalApplyResponse,
  type ProposalRejectResponse,
  type SavedActivity,
  type CreateActivityPreview,
  type UpdateActivityPreview,
  type ReportProgressPreview,
  type CorrectProgressPreview,
  type CompleteActivityPreview,
  type ReopenActivityPreview,
  type ConversationStateOut,
  getActivityProgress,
  type ProgressListResponse,
} from '../../api/assistant'
import { ApiError } from '../../api/client'
import { VoiceRecordingSection } from './voice/VoiceRecordingSection'
import { ContinuousCaptureSection } from './voice/ContinuousCaptureSection'
import { useSpeechPlayer } from './voice/useSpeechPlayer'
import { SpeechPlaybackControls } from './voice/SpeechPlaybackControls'
import './TypedAssistantSection.css'

interface TypedAssistantSectionProps {
  householdId: string
  householdTimezone?: string
  householdName?: string
}

export function TypedAssistantSection({
  householdId,
  householdTimezone = 'Asia/Kolkata',
  householdName = 'Household',
}: TypedAssistantSectionProps) {
  // Input state
  const [inputText, setInputText] = useState('')
  const [clarificationReply, setClarificationReply] = useState('')
  const [rejectReason, setRejectReason] = useState('')

  // Conversation & focus state (Phase 3B)
  const [conversationState, setConversationState] = useState<ConversationStateOut | null>(null)
  const [isResettingConv, setIsResettingConv] = useState(false)

  // Workflow & interpretation response state
  const [activeResponse, setActiveResponse] = useState<AssistantInterpretationResponse | null>(null)
  const [lastCommittedResult, setLastCommittedResult] = useState<ProposalApplyResponse | null>(null)
  const [lastRejectedResult, setLastRejectedResult] = useState<ProposalRejectResponse | null>(null)

  // Loading & network state
  const [isLoading, setIsLoading] = useState(false)
  const [isApplying, setIsApplying] = useState(false)
  const [isRejecting, setIsRejecting] = useState(false)
  const [isRecordingActive, setIsRecordingActive] = useState(false)
  const [generalError, setGeneralError] = useState<string | null>(null)
  const [saveUnknownState, setSaveUnknownState] = useState<boolean>(false)

  // Speech playback hook (Phase 5B.2 & 5C.1)
  const {
    state: speechState,
    isMuted: isSpeechMuted,
    activeSpeechId,
    error: speechError,
    replayInfo: speechReplayInfo,
    isReplayAvailable: isSpeechReplayAvailable,
    play: playSpeech,
    stop: stopSpeech,
    toggleMute: toggleSpeechMute,
    clearError: clearSpeechError,
  } = useSpeechPlayer({
    householdId,
    isRecording: isRecordingActive,
  })

  // Progress inspection handler
  const handleInspectProgress = async (actId: string) => {
    if (inspectingActivityId === actId) {
      setInspectingActivityId(null)
      setProgressDetails(null)
      return
    }
    setInspectingActivityId(actId)
    setIsLoadingProgress(true)
    try {
      const data = await getActivityProgress(householdId, actId)
      setProgressDetails(data)
    } catch (err) {
      setGeneralError(err instanceof Error ? err.message : 'Failed to load progress details.')
    } finally {
      setIsLoadingProgress(false)
    }
  }

  // Activities inspection drawer & archive mode (Phase 3D.2)
  const [showActivities, setShowActivities] = useState(false)
  const [showTestingDetails, setShowTestingDetails] = useState(false)
  const [activitiesList, setActivitiesList] = useState<SavedActivity[]>([])
  const [isLoadingActivities, setIsLoadingActivities] = useState(false)
  const [activityViewMode, setActivityViewMode] = useState<'active' | 'archive'>('active')
  const [reopeningActivityId, setReopeningActivityId] = useState<string | null>(null)

  // Progress inspection state
  const [inspectingActivityId, setInspectingActivityId] = useState<string | null>(null)
  const [progressDetails, setProgressDetails] = useState<ProgressListResponse | null>(null)
  const [isLoadingProgress, setIsLoadingProgress] = useState(false)

  // Manual fallback create modal/form state
  const [showManualCreate, setShowManualCreate] = useState(false)
  const [manualTitle, setManualTitle] = useState('')
  const [manualDate, setManualDate] = useState('')

  // Abort controller refs for in-flight requests and household isolation
  const activeAbortCtrl = useRef<AbortController | null>(null)
  const activeHouseholdIdRef = useRef(householdId)

  // Clear household-scoped UI state and stop obsolete requests on context change
  useEffect(() => {
    if (activeHouseholdIdRef.current !== householdId) {
      if (activeAbortCtrl.current) {
        activeAbortCtrl.current.abort()
        activeAbortCtrl.current = null
      }
      activeHouseholdIdRef.current = householdId
      setInputText('')
      setClarificationReply('')
      setActiveResponse(null)
      setLastCommittedResult(null)
      setLastRejectedResult(null)
      setGeneralError(null)
      setSaveUnknownState(false)
      setActivitiesList([])
      setShowActivities(false)
      setConversationState(null)
    }
  }, [householdId])

  // Fetch current conversation state
  const refreshConversation = useCallback(async () => {
    try {
      const conv = await getCurrentConversation(householdId)
      if (activeHouseholdIdRef.current === householdId) {
        setConversationState(conv)
      }
    } catch {
      // Ignored for graceful fallback
    }
  }, [householdId])

  useEffect(() => {
    refreshConversation()
  }, [refreshConversation])

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (activeAbortCtrl.current) {
        activeAbortCtrl.current.abort()
      }
    }
  }, [])

  // Handle explicit conversation reset
  const handleResetConversation = async () => {
    if (!conversationState || isResettingConv) return
    setIsResettingConv(true)
    setGeneralError(null)
    try {
      await resetConversation(householdId, conversationState.conversation_id, conversationState.revision)
      setActiveResponse(null)
      setInputText('')
      setClarificationReply('')
      await refreshConversation()
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setGeneralError(err.message || 'Failed to reset conversation.')
      } else {
        setGeneralError('Could not reset conversation.')
      }
    } finally {
      setIsResettingConv(false)
    }
  }

  // Load activities list (supports Active vs Archive view)
  const refreshActivities = useCallback(async () => {
    setIsLoadingActivities(true)
    try {
      const isArchived = activityViewMode === 'archive'
      const res = await listHouseholdActivities(householdId, isArchived)
      if (activeHouseholdIdRef.current === householdId) {
        setActivitiesList(res.activities)
      }
    } catch {
      if (activeHouseholdIdRef.current === householdId) {
        setGeneralError('Could not fetch saved activities.')
      }
    } finally {
      if (activeHouseholdIdRef.current === householdId) {
        setIsLoadingActivities(false)
      }
    }
  }, [householdId, activityViewMode])

  useEffect(() => {
    if (showActivities) {
      refreshActivities()
    }
  }, [showActivities, activityViewMode, refreshActivities])

  // Direct manual Reopen handler for archived activities
  const handleReopenArchivedActivity = async (act: SavedActivity) => {
    setReopeningActivityId(act.id)
    setGeneralError(null)
    try {
      await reopenActivity(householdId, act.id, act.version, 'in_progress', 'Reopened from archive view')
      await refreshActivities()
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setGeneralError(err.message || 'Failed to reopen archived activity.')
      } else {
        setGeneralError('An unexpected error occurred while reopening.')
      }
    } finally {
      setReopeningActivityId(null)
    }
  }

  // Core natural-language request interpreter (shared between typed input and reviewed speech)
  const submitAssistantText = async (textToInterpret: string): Promise<boolean> => {
    const trimmed = textToInterpret.trim()
    if (!trimmed || isLoading) return false

    setGeneralError(null)
    setSaveUnknownState(false)
    setIsLoading(true)

    // Abort prior request
    if (activeAbortCtrl.current) {
      activeAbortCtrl.current.abort()
    }
    const ctrl = new AbortController()
    activeAbortCtrl.current = ctrl

    try {
      const res = await interpretText(
        householdId,
        { text: trimmed, timezone: householdTimezone },
        ctrl.signal
      )
      if (activeHouseholdIdRef.current === householdId) {
        setActiveResponse(res)
        setLastCommittedResult(null)
        setLastRejectedResult(null)
      }
      return true
    } catch (err: unknown) {
      if (activeHouseholdIdRef.current === householdId) {
        if (err instanceof ApiError) {
          if (err.isAborted) return false
          if (err.isTimeout) {
            setGeneralError('Request timed out. LM Studio took too long to reply. Your input is preserved.')
          } else {
            setGeneralError(err.message || 'Assistant request failed.')
          }
        } else {
          setGeneralError('An unexpected error occurred.')
        }
      }
      return false
    } finally {
      if (activeHouseholdIdRef.current === householdId) {
        setIsLoading(false)
        activeAbortCtrl.current = null
      }
    }
  }

  // Submit typed natural-language request
  const handleSubmitPrompt = async (e: FormEvent) => {
    e.preventDefault()
    const trimmed = inputText.trim()
    if (!trimmed || isLoading) return
    await submitAssistantText(trimmed)
  }

  // Submit confirmed speech transcript
  const handleSpeechSubmit = async (reviewedText: string): Promise<boolean> => {
    return await submitAssistantText(reviewedText)
  }

  // Submit speech transcript as clarification reply
  const handleSpeechAnswerClarification = async (
    replyText: string,
    target: { workflowId: string; clarificationId: string; revision: number }
  ): Promise<boolean> => {
    return await submitClarificationReply(replyText, target)
  }

  // Answer clarification question (shared by typed form and voice)
  const submitClarificationReply = async (
    replyText: string,
    target?: { workflowId: string; clarificationId: string; revision: number }
  ): Promise<boolean> => {
    if (!activeResponse || activeResponse.result_kind !== 'clarify') return false
    const workflowId = target ? target.workflowId : activeResponse.workflow_id
    const clarificationId = target ? target.clarificationId : activeResponse.clarification_id
    const revision = target ? target.revision : activeResponse.workflow_revision

    setGeneralError(null)
    setIsLoading(true)

    if (activeAbortCtrl.current) {
      activeAbortCtrl.current.abort()
    }
    const ctrl = new AbortController()
    activeAbortCtrl.current = ctrl

    try {
      const res = await replyToClarification(
        householdId,
        {
          workflow_id: workflowId,
          expected_revision: revision,
          clarification_id: clarificationId,
          reply_text: replyText,
        },
        ctrl.signal
      )
      if (activeHouseholdIdRef.current === householdId) {
        setActiveResponse(res)
        setClarificationReply('')
      }
      return true
    } catch (err: unknown) {
      if (activeHouseholdIdRef.current === householdId) {
        if (err instanceof ApiError) {
          if (err.isAborted) return false
          if (err.isTimeout) {
            setGeneralError('Clarification submission timed out. Please try again.')
          } else if (err.status === 409) {
            setGeneralError(
              typeof err.detail === 'string'
                ? err.detail
                : 'Clarification revision mismatch or concurrency conflict. The workflow state may have updated.'
            )
          } else if (err.status === 404 || err.status === 410) {
            setGeneralError(
              'The clarification workflow is no longer active or has expired. Please submit a new request.'
            )
          } else {
            setGeneralError(err.message || 'Failed to submit clarification.')
          }
        } else {
          setGeneralError('An unexpected error occurred while replying to clarification.')
        }
      }
      return false
    } finally {
      if (activeHouseholdIdRef.current === householdId) {
        setIsLoading(false)
        activeAbortCtrl.current = null
      }
    }
  }

  // Answer clarification question (typed form handler)
  const handleReplyClarification = async (e: FormEvent) => {
    e.preventDefault()
    if (!activeResponse || activeResponse.result_kind !== 'clarify') return
    const trimmed = clarificationReply.trim()
    if (!trimmed || isLoading) return
    await submitClarificationReply(trimmed)
  }

  // Explicit proposal Save/Apply
  const handleApplyProposal = async () => {
    if (!activeResponse || activeResponse.result_kind !== 'proposal_preview') return
    if (isApplying) return

    setGeneralError(null)
    setIsApplying(true)
    setSaveUnknownState(false)

    try {
      const res = await applyProposal(
        householdId,
        activeResponse.proposal_id,
        activeResponse.workflow_revision
      )
      if (activeHouseholdIdRef.current === householdId) {
        setLastCommittedResult(res)
        setActiveResponse(null) // Cleared out of pending review
        // Auto-refresh activities list if visible
        if (showActivities) {
          refreshActivities()
        }
      }
    } catch (err: unknown) {
      if (activeHouseholdIdRef.current === householdId) {
        if (err instanceof ApiError) {
          if (err.isTimeout || err.isNetworkError) {
            setSaveUnknownState(true)
            setGeneralError(
              'Network connection timed out or dropped while saving. The proposal may have committed. You can safely retry "Save Proposal" to recover the saved state.'
            )
          } else if (err.status === 409) {
            setGeneralError(
              typeof err.detail === 'string'
                ? err.detail
                : 'Concurrency or expiration conflict: The proposal or underlying activity has changed.'
            )
          } else {
            setGeneralError(err.message || 'Failed to save proposal.')
          }
        } else {
          setGeneralError('An unexpected error occurred while saving.')
        }
      }
    } finally {
      if (activeHouseholdIdRef.current === householdId) {
        setIsApplying(false)
      }
    }
  }

  // Explicit proposal Reject
  const handleRejectProposal = async () => {
    if (!activeResponse || activeResponse.result_kind !== 'proposal_preview') return
    if (isRejecting) return

    setGeneralError(null)
    setIsRejecting(true)

    try {
      const res = await rejectProposal(
        householdId,
        activeResponse.proposal_id,
        activeResponse.workflow_revision,
        rejectReason.trim() || undefined
      )
      if (activeHouseholdIdRef.current === householdId) {
        setLastRejectedResult(res)
        setActiveResponse(null)
        setRejectReason('')
      }
    } catch (err: unknown) {
      if (activeHouseholdIdRef.current === householdId) {
        if (err instanceof ApiError) {
          setGeneralError(err.message || 'Failed to reject proposal.')
        } else {
          setGeneralError('An unexpected error occurred while rejecting.')
        }
      }
    } finally {
      if (activeHouseholdIdRef.current === householdId) {
        setIsRejecting(false)
      }
    }
  }

  // Manual fallback create
  const handleManualCreateSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!manualTitle.trim()) return

    setIsLoading(true)
    setGeneralError(null)
    try {
      await manualCreateActivity(householdId, {
        title: manualTitle.trim(),
        scheduled_date: manualDate || null,
        subject_type: 'adult',
      })
      setManualTitle('')
      setManualDate('')
      setShowManualCreate(false)
      if (showActivities) {
        refreshActivities()
      }
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setGeneralError(err.message || 'Manual create failed.')
      }
    } finally {
      setIsLoading(false)
    }
  }

  // Cancel in-flight assistant request
  const handleCancelRequest = () => {
    if (activeAbortCtrl.current) {
      activeAbortCtrl.current.abort()
      activeAbortCtrl.current = null
      setIsLoading(false)
      setGeneralError('Request cancelled by user.')
    }
  }

  // Reset workflow
  const handleResetWorkflow = () => {
    handleCancelRequest()
    stopSpeech()
    setActiveResponse(null)
    setLastCommittedResult(null)
    setLastRejectedResult(null)
    setGeneralError(null)
    setSaveUnknownState(false)
  }

  return (
    <section className="dashboard-card assistant-container" aria-labelledby="assistant-heading">
      {/* Header */}
      <div className="assistant-header">
        <div>
          <h2 id="assistant-heading" className="assistant-title">
            Assistant & Voice Studio (Iteration 2)
          </h2>
          <p className="assistant-subtitle">
            Natural-language activity creation, updates, and speech recognition in {householdName} ({householdTimezone}).
          </p>
        </div>
        <div className="assistant-actions-top">
          <button
            type="button"
            className="assistant-btn-secondary"
            onClick={() => setShowTestingDetails((prev) => !prev)}
            title="Toggle testing metadata and workflow IDs"
          >
            {showTestingDetails ? 'Hide Testing IDs' : 'Show Testing IDs'}
          </button>
          <button
            type="button"
            className="assistant-btn-secondary"
            onClick={() => {
              const next = !showActivities
              setShowActivities(next)
              if (next) refreshActivities()
            }}
          >
            {showActivities ? 'Hide Activities' : 'Inspect Activities'}
          </button>
          <button
            type="button"
            className="assistant-btn-secondary"
            onClick={() => setShowManualCreate((prev) => !prev)}
          >
            {showManualCreate ? 'Close Manual' : 'Manual Create'}
          </button>
          <button
            type="button"
            className="assistant-btn-secondary"
            onClick={handleResetConversation}
            disabled={isResettingConv || !conversationState}
            title="Reset active conversational focus and pending context without deleting activities"
          >
            {isResettingConv ? 'Resetting...' : 'Reset Conversation'}
          </button>
          {(activeResponse || lastCommittedResult || lastRejectedResult) && (
            <button
              type="button"
              className="assistant-btn-secondary"
              onClick={handleResetWorkflow}
            >
              New Request
            </button>
          )}
        </div>
      </div>

      {/* Testing Diagnostic Disclosure (Phase 4C.3) */}
      {showTestingDetails && (
        <div
          className="assistant-testing-disclosure"
          style={{
            background: 'var(--color-warm-surface)',
            border: '1px dashed var(--color-warm-border)',
            borderRadius: 6,
            padding: '0.6rem 0.85rem',
            fontSize: '0.75rem',
            color: 'var(--color-ink-muted)',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.35rem',
          }}
          aria-label="Testing Diagnostics"
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 600, color: 'var(--color-ink-primary)' }}>
            <span>Testing Diagnostics & IDs</span>
            <span>Household: <code>{householdId}</code></span>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem' }}>
            <span>Conversation ID: <code>{conversationState?.conversation_id || 'none'}</code></span>
            <span>Focus Activity ID: <code>{conversationState?.current_focus?.activity_id || 'none'}</code></span>
            <span>
              Active Workflow ID:{' '}
              <code>
                {activeResponse && 'workflow_id' in activeResponse && typeof activeResponse.workflow_id === 'string'
                  ? activeResponse.workflow_id
                  : 'none'}
              </code>
            </span>
            {activeResponse && 'workflow_revision' in activeResponse && (
              <span>Revision: <code>{activeResponse.workflow_revision}</code></span>
            )}
            {activeResponse && 'proposal_id' in activeResponse && (
              <span>Proposal ID: <code>{activeResponse.proposal_id}</code></span>
            )}
            {activeResponse && 'clarification_id' in activeResponse && (
              <span>Clarification ID: <code>{activeResponse.clarification_id}</code></span>
            )}
          </div>
        </div>
      )}

      {/* Workflow Stage Map Banner (Phase 4C.3 Testing Guide) */}
      <div
        className="assistant-journey-guide"
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: '0.5rem',
          fontSize: '0.75rem',
          color: 'var(--color-ink-muted)',
          background: 'var(--color-warm-muted)',
          padding: '0.4rem 0.75rem',
          borderRadius: 4,
          border: '1px solid var(--color-warm-border)',
          overflowX: 'auto',
          whiteSpace: 'nowrap',
        }}
      >
        <span style={{ fontWeight: 600, color: 'var(--color-ink-primary)' }}>Testing Stages:</span>
        <span>1. Speak or Type</span>
        <span>&rarr;</span>
        <span>2. Review Transcript (Confirm)</span>
        <span>&rarr;</span>
        <span>3. Send Request / Send Answer</span>
        <span>&rarr;</span>
        <span>4. Review Proposal</span>
        <span>&rarr;</span>
        <span>5. Save Proposal</span>
        <span>&rarr;</span>
        <span>6. Inspect Persistence</span>
      </div>

      {/* Manual Fallback Structured Form */}
      {showManualCreate && (
        <form onSubmit={handleManualCreateSubmit} className="assistant-card" style={{ background: 'var(--color-warm-muted)' }}>
          <h3 style={{ margin: 0, fontSize: '0.875rem' }}>Manual Activity Create (Provider Fallback)</h3>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <input
              type="text"
              placeholder="Activity Title *"
              value={manualTitle}
              onChange={(e) => setManualTitle(e.target.value)}
              required
              style={{ flex: 1, padding: '0.4rem', borderRadius: 4, border: '1px solid var(--color-warm-border)' }}
            />
            <input
              type="date"
              value={manualDate}
              onChange={(e) => setManualDate(e.target.value)}
              style={{ padding: '0.4rem', borderRadius: 4, border: '1px solid var(--color-warm-border)' }}
            />
            <button
              type="submit"
              disabled={isLoading || !manualTitle.trim()}
              className="assistant-submit-btn"
            >
              Save Manually
            </button>
          </div>
        </form>
      )}

      {/* Announcements: Error / Timeout / Unknown State */}
      {generalError && (
        <div className="assistant-banner assistant-banner-error" role="alert">
          <strong>Notice:</strong> {generalError}
        </div>
      )}

      {/* Announcements: Committed Result Confirmation */}
      {lastCommittedResult && (
        <div className="assistant-banner assistant-banner-success" role="status">
          <strong>
            {lastCommittedResult.is_replayed ? 'Committed Result Recovered:' : 'Activity Saved:'}
          </strong>{' '}
          {lastCommittedResult.message}
          <div style={{ fontSize: '0.75rem', marginTop: '0.25rem' }}>
            Activity ID: <code>{lastCommittedResult.activity_id}</code> | Committed at:{' '}
            {new Date(lastCommittedResult.applied_at).toLocaleTimeString()}
          </div>
          {lastCommittedResult.speech && (
            <SpeechPlaybackControls
              speech={lastCommittedResult.speech}
              responseId={`applied-${lastCommittedResult.proposal_id}`}
              playbackState={speechState}
              isMuted={isSpeechMuted}
              activeSpeechId={activeSpeechId}
              error={speechError}
              replayInfo={speechReplayInfo}
              isReplayCached={isSpeechReplayAvailable(`applied-${lastCommittedResult.proposal_id}`)}
              isRecording={isRecordingActive}
              onPlay={playSpeech}
              onStop={stopSpeech}
              onToggleMute={toggleSpeechMute}
              onClearError={clearSpeechError}
            />
          )}
        </div>
      )}

      {/* Announcements: Rejected Result Confirmation */}
      {lastRejectedResult && (
        <div className="assistant-banner assistant-banner-info" role="status">
          <strong>Proposal Discarded:</strong> {lastRejectedResult.message}
          <div style={{ fontSize: '0.75rem', marginTop: '0.25rem' }}>
            Zero activities or events were changed.
          </div>
          {lastRejectedResult.speech && (
            <SpeechPlaybackControls
              speech={lastRejectedResult.speech}
              responseId={`rejected-${lastRejectedResult.proposal_id}`}
              playbackState={speechState}
              isMuted={isSpeechMuted}
              activeSpeechId={activeSpeechId}
              error={speechError}
              replayInfo={speechReplayInfo}
              isReplayCached={isSpeechReplayAvailable(`rejected-${lastRejectedResult.proposal_id}`)}
              isRecording={isRecordingActive}
              onPlay={playSpeech}
              onStop={stopSpeech}
              onToggleMute={toggleSpeechMute}
              onClearError={clearSpeechError}
            />
          )}
        </div>
      )}

      {/* Voice Recording Interface (Phase 4A.3, 4B.2, 4C.1, 4C.2) */}
      <VoiceRecordingSection
        householdId={householdId}
        onSubmitToAssistant={handleSpeechSubmit}
        onSubmitAnswer={handleSpeechAnswerClarification}
        isAssistantBusy={isLoading || isApplying || isRejecting}
        onRecordingStateChange={setIsRecordingActive}
        pendingClarification={
          activeResponse && activeResponse.result_kind === 'clarify'
            ? {
                workflowId: activeResponse.workflow_id,
                clarificationId: activeResponse.clarification_id,
                revision: activeResponse.workflow_revision,
                question: activeResponse.question,
              }
            : null
        }
      />

      {/* Continuous Conversation Diagnostic (Phase 6B.2) */}
      <ContinuousCaptureSection
        householdId={householdId}
        onActivityApplied={refreshActivities}
      />

      {/* Prompt Form */}
      <form onSubmit={handleSubmitPrompt} className="assistant-input-form">
        <label htmlFor="assistant-input" style={{ fontSize: '0.8125rem', fontWeight: 500 }}>
          Enter a request (e.g., &quot;Schedule yoga tomorrow at 8am&quot; or &quot;Move yoga to 9am&quot;)
        </label>
        <textarea
          id="assistant-input"
          className="assistant-textarea"
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          placeholder="Type your request here..."
          disabled={isLoading || isApplying || isRejecting}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              handleSubmitPrompt(e)
            }
          }}
        />
        <div className="assistant-form-footer">
          <span className="assistant-hint">Press Enter to submit, Shift+Enter for new line.</span>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            {isLoading && (
              <button
                type="button"
                className="assistant-btn-secondary"
                onClick={handleCancelRequest}
              >
                Cancel
              </button>
            )}
            <button
              type="submit"
              className="assistant-submit-btn"
              disabled={isLoading || !inputText.trim()}
            >
              {isLoading ? 'Interpreting...' : 'Submit Request'}
            </button>
          </div>
        </div>
      </form>

      {/* Active Result Rendering */}
      {activeResponse && (
        <div className="assistant-active-result" aria-live="polite">
          {/* A. Pending Proposal Review */}
          {activeResponse.result_kind === 'proposal_preview' && (
            <div className="assistant-card" data-testid="proposal-review-card">
              <div className="assistant-card-header">
                <div>
                  <span className="assistant-badge badge-review">Pending Review</span>
                  <span style={{ fontSize: '0.8125rem', fontWeight: 600, marginLeft: '0.5rem' }}>
                    {activeResponse.operation.operation === 'create_activity' && 'New Activity Proposal'}
                    {activeResponse.operation.operation === 'update_activity' && 'Edit Activity Proposal'}
                    {activeResponse.operation.operation === 'report_progress' && 'Report Progress Proposal'}
                    {activeResponse.operation.operation === 'correct_progress' && 'Correct Progress Proposal'}
                    {activeResponse.operation.operation === 'complete_activity' && 'Complete Activity Proposal'}
                    {activeResponse.operation.operation === 'reopen_activity' && 'Reopen Activity Proposal'}
                  </span>
                </div>
                <span style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                  Expires: {new Date(activeResponse.expires_at).toLocaleTimeString()}
                </span>
              </div>

              {/* Conversational message from assistant */}
              {activeResponse.assistant_message && (
                <div className="assistant-conversational-message" style={{ margin: '0.4rem 0 0.6rem 0', fontSize: '0.875rem', color: 'var(--color-ink)' }}>
                  💬 {activeResponse.assistant_message}
                </div>
              )}

              {activeResponse.operation.operation === 'create_activity' && (
                <CreateProposalView preview={activeResponse.operation} timezone={householdTimezone} />
              )}

              {activeResponse.operation.operation === 'update_activity' && (
                <UpdateProposalView preview={activeResponse.operation} timezone={householdTimezone} />
              )}

              {activeResponse.operation.operation === 'report_progress' && (
                <ReportProgressProposalView preview={activeResponse.operation} timezone={householdTimezone} />
              )}

              {activeResponse.operation.operation === 'correct_progress' && (
                <CorrectProgressProposalView preview={activeResponse.operation} timezone={householdTimezone} />
              )}

              {activeResponse.operation.operation === 'complete_activity' && (
                <CompleteActivityProposalView preview={activeResponse.operation} timezone={householdTimezone} />
              )}

              {activeResponse.operation.operation === 'reopen_activity' && (
                <ReopenActivityProposalView preview={activeResponse.operation} timezone={householdTimezone} />
              )}

              {/* Actions */}
              <div style={{ marginTop: '0.5rem' }}>
                <label htmlFor="reject-reason-input" style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                  Optional reason if rejecting:
                </label>
                <input
                  id="reject-reason-input"
                  type="text"
                  placeholder="e.g., Wrong time or cancelled"
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                  style={{ width: '100%', boxSizing: 'border-box', padding: '0.35rem', fontSize: '0.8125rem', borderRadius: 4, border: '1px solid var(--color-warm-border)', marginTop: '0.2rem' }}
                />
              </div>

              <div className="assistant-card-actions">
                <button
                  type="button"
                  className="assistant-btn-apply"
                  onClick={handleApplyProposal}
                  disabled={isApplying || isRejecting}
                >
                  {isApplying ? 'Saving...' : saveUnknownState ? 'Retry Save (Recover)' : 'Save Proposal'}
                </button>
                <button
                  type="button"
                  className="assistant-btn-reject"
                  onClick={handleRejectProposal}
                  disabled={isApplying || isRejecting}
                >
                  {isRejecting ? 'Rejecting...' : 'Reject & Discard'}
                </button>
              </div>

              {/* Grounded Speech Controls */}
              {activeResponse.speech && (
                <SpeechPlaybackControls
                  speech={activeResponse.speech}
                  responseId={`proposal-${activeResponse.proposal_id}`}
                  playbackState={speechState}
                  isMuted={isSpeechMuted}
                  activeSpeechId={activeSpeechId}
                  error={speechError}
                  replayInfo={speechReplayInfo}
                  isReplayCached={isSpeechReplayAvailable(`proposal-${activeResponse.proposal_id}`)}
                  isRecording={isRecordingActive}
                  onPlay={playSpeech}
                  onStop={stopSpeech}
                  onToggleMute={toggleSpeechMute}
                  onClearError={clearSpeechError}
                />
              )}
            </div>
          )}

          {/* B. Clarification Required */}
          {activeResponse.result_kind === 'clarify' && (
            <div className="assistant-card" data-testid="clarification-card">
              <div className="assistant-card-header">
                <div>
                  <span className="assistant-badge badge-clarify">Clarification</span>
                  <span style={{ fontSize: '0.8125rem', fontWeight: 600, marginLeft: '0.5rem' }}>
                    Turn #{activeResponse.turn_number}
                  </span>
                </div>
              </div>

              {/* Render conversational message if distinct from canonical question */}
              {activeResponse.assistant_message && activeResponse.assistant_message !== activeResponse.question && (
                <div style={{ margin: '0.35rem 0', fontSize: '0.875rem', color: 'var(--color-ink)' }}>
                  💬 {activeResponse.assistant_message}
                </div>
              )}

              <p style={{ margin: '0.25rem 0', fontSize: '0.875rem', fontWeight: 600 }}>
                {activeResponse.question}
              </p>

              {/* Candidate options if provided */}
              {activeResponse.candidate_activities.length > 0 && (
                <div>
                  <span style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                    Possible candidate matches:
                  </span>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', marginTop: '0.35rem' }}>
                    {activeResponse.candidate_activities.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        className="assistant-btn-secondary"
                        style={{ textAlign: 'left', padding: '0.4rem 0.6rem' }}
                        onClick={() => setClarificationReply(c.title)}
                      >
                        <strong>{c.title}</strong>{' '}
                        {c.scheduled_date ? `(${c.scheduled_date})` : ''} [{c.status}]
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <form onSubmit={handleReplyClarification} style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem' }}>
                <input
                  type="text"
                  placeholder="Type your answer to clarify..."
                  value={clarificationReply}
                  onChange={(e) => setClarificationReply(e.target.value)}
                  disabled={isLoading}
                  style={{ flex: 1, padding: '0.45rem', fontSize: '0.875rem', borderRadius: 4, border: '1px solid var(--color-warm-border)' }}
                />
                <button
                  type="submit"
                  className="assistant-submit-btn"
                  disabled={isLoading || !clarificationReply.trim()}
                >
                  {isLoading ? 'Submitting...' : 'Reply'}
                </button>
              </form>

              {/* Grounded Speech Controls */}
              {activeResponse.speech && (
                <SpeechPlaybackControls
                  speech={activeResponse.speech}
                  responseId={`clarify-${activeResponse.clarification_id || activeResponse.workflow_id}`}
                  playbackState={speechState}
                  isMuted={isSpeechMuted}
                  activeSpeechId={activeSpeechId}
                  error={speechError}
                  replayInfo={speechReplayInfo}
                  isReplayCached={isSpeechReplayAvailable(`clarify-${activeResponse.clarification_id || activeResponse.workflow_id}`)}
                  isRecording={isRecordingActive}
                  onPlay={playSpeech}
                  onStop={stopSpeech}
                  onToggleMute={toggleSpeechMute}
                  onClearError={clearSpeechError}
                />
              )}
            </div>
          )}

          {/* C. Query Result (Read-Only) */}
          {activeResponse.result_kind === 'query_result' && (
            <div className="assistant-card" data-testid="query-result-card">
              <div className="assistant-card-header">
                <div>
                  <span className="assistant-badge badge-query">Query Results</span>
                  <span style={{ fontSize: '0.8125rem', fontWeight: 600, marginLeft: '0.5rem' }}>
                    {activeResponse.total_matches} match{activeResponse.total_matches === 1 ? '' : 'es'} found
                  </span>
                </div>
              </div>
              {activeResponse.assistant_message && (
                <div style={{ margin: '0.35rem 0', fontSize: '0.875rem', color: 'var(--color-ink)' }}>
                  💬 {activeResponse.assistant_message}
                </div>
              )}
              {activeResponse.notice && (
                <p style={{ margin: 0, fontSize: '0.8125rem', color: 'var(--color-ink-muted)' }}>
                  {activeResponse.notice}
                </p>
              )}
              {activeResponse.matching_activities.length === 0 ? (
                <p style={{ fontStyle: 'italic', fontSize: '0.8125rem', color: 'var(--color-ink-muted)' }}>
                  No activities matched your query in this household.
                </p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
                  {activeResponse.matching_activities.map((m) => (
                    <div key={m.id} className="activity-row-item">
                      <div>
                        <strong>{m.title}</strong>
                        {m.location && <span> &bull; {m.location}</span>}
                      </div>
                      <span style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                        {m.scheduled_date || (m.scheduled_start ? new Date(m.scheduled_start).toLocaleString() : 'Unscheduled')}
                      </span>
                    </div>
                  ))}
                </div>
              )}

              {/* Grounded Speech Controls */}
              {activeResponse.speech && (
                <SpeechPlaybackControls
                  speech={activeResponse.speech}
                  responseId="query-results"
                  playbackState={speechState}
                  isMuted={isSpeechMuted}
                  activeSpeechId={activeSpeechId}
                  error={speechError}
                  replayInfo={speechReplayInfo}
                  isReplayCached={isSpeechReplayAvailable("query-results")}
                  isRecording={isRecordingActive}
                  onPlay={playSpeech}
                  onStop={stopSpeech}
                  onToggleMute={toggleSpeechMute}
                  onClearError={clearSpeechError}
                />
              )}
            </div>
          )}

          {/* D. No Action / Negation / Unsupported */}
          {activeResponse.result_kind === 'no_action' && (
            <div className="assistant-card" data-testid="no-action-card">
              <div className="assistant-card-header">
                <span className="assistant-badge badge-rejected">No Action Taken</span>
              </div>
              {activeResponse.assistant_message && (
                <div style={{ margin: '0.35rem 0', fontSize: '0.875rem', color: 'var(--color-ink)' }}>
                  💬 {activeResponse.assistant_message}
                </div>
              )}
              <p style={{ margin: 0, fontSize: '0.875rem' }}>{activeResponse.reason}</p>
              {activeResponse.preserved_intent && (
                <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                  Preserved Intent: {activeResponse.preserved_intent}
                </p>
              )}

              {/* Grounded Speech Controls */}
              {activeResponse.speech && (
                <SpeechPlaybackControls
                  speech={activeResponse.speech}
                  responseId="no-action"
                  playbackState={speechState}
                  isMuted={isSpeechMuted}
                  activeSpeechId={activeSpeechId}
                  error={speechError}
                  replayInfo={speechReplayInfo}
                  isReplayCached={isSpeechReplayAvailable("no-action")}
                  isRecording={isRecordingActive}
                  onPlay={playSpeech}
                  onStop={stopSpeech}
                  onToggleMute={toggleSpeechMute}
                  onClearError={clearSpeechError}
                />
              )}
            </div>
          )}

          {/* E. Error Response */}
          {activeResponse.result_kind === 'error' && (
            <div className="assistant-card" style={{ borderColor: 'var(--color-error-border)' }} data-testid="error-card">
              <div className="assistant-card-header">
                <span className="assistant-badge" style={{ background: '#fee2e2', color: 'var(--color-error-text)' }}>
                  {activeResponse.error_code}
                </span>
              </div>
              <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--color-error-text)' }}>
                {activeResponse.message}
              </p>

              {/* Grounded Speech Controls */}
              {activeResponse.speech && (
                <SpeechPlaybackControls
                  speech={activeResponse.speech}
                  responseId={`error-${activeResponse.error_code}`}
                  playbackState={speechState}
                  isMuted={isSpeechMuted}
                  activeSpeechId={activeSpeechId}
                  error={speechError}
                  replayInfo={speechReplayInfo}
                  isReplayCached={isSpeechReplayAvailable(`error-${activeResponse.error_code}`)}
                  isRecording={isRecordingActive}
                  onPlay={playSpeech}
                  onStop={stopSpeech}
                  onToggleMute={toggleSpeechMute}
                  onClearError={clearSpeechError}
                />
              )}
            </div>
          )}
        </div>
      )}

      {/* Activities Inspector Drawer */}
      {showActivities && (
        <div className="saved-activities-drawer">
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <h3 style={{ margin: 0, fontSize: '0.9375rem', fontWeight: 600 }}>
                {activityViewMode === 'active' ? 'Active Activities' : 'Completed Archive'} ({activitiesList.length})
              </h3>
              <div style={{ display: 'inline-flex', borderRadius: 4, overflow: 'hidden', border: '1px solid var(--color-warm-border)' }}>
                <button
                  type="button"
                  style={{
                    padding: '0.2rem 0.5rem',
                    fontSize: '0.75rem',
                    background: activityViewMode === 'active' ? '#e2ede8' : 'transparent',
                    fontWeight: activityViewMode === 'active' ? 600 : 400,
                    border: 'none',
                    cursor: 'pointer',
                  }}
                  onClick={() => setActivityViewMode('active')}
                >
                  Active
                </button>
                <button
                  type="button"
                  style={{
                    padding: '0.2rem 0.5rem',
                    fontSize: '0.75rem',
                    background: activityViewMode === 'archive' ? '#e2ede8' : 'transparent',
                    fontWeight: activityViewMode === 'archive' ? 600 : 400,
                    border: 'none',
                    borderLeft: '1px solid var(--color-warm-border)',
                    cursor: 'pointer',
                  }}
                  onClick={() => setActivityViewMode('archive')}
                >
                  Archive (30d)
                </button>
              </div>
            </div>
            <button
              type="button"
              className="assistant-btn-secondary"
              onClick={refreshActivities}
              disabled={isLoadingActivities}
            >
              {isLoadingActivities ? 'Refreshing...' : 'Refresh List'}
            </button>
          </div>

          {activityViewMode === 'archive' && (
            <div style={{ marginTop: '0.5rem', padding: '0.4rem 0.6rem', fontSize: '0.75rem', color: 'var(--color-ink-muted)', background: 'var(--color-warm-muted)', borderRadius: 4 }}>
              ℹ️ <strong>30-Day Retention Policy:</strong> Completed activities remain eligible to reopen for 30 days following completion. Expired records are automatically removed.
            </div>
          )}

          <div className="activities-grid" style={{ marginTop: '0.75rem' }}>
            {activitiesList.length === 0 ? (
              <p style={{ fontSize: '0.8125rem', color: 'var(--color-ink-muted)', fontStyle: 'italic' }}>
                {activityViewMode === 'active'
                  ? 'No active activities currently saved in this household.'
                  : 'No archived completed activities available to reopen.'}
              </p>
            ) : (
              activitiesList.map((act) => (
                <div key={act.id} className="activity-row-item">
                  <div>
                    <strong>{act.title}</strong>
                    <span style={{ fontSize: '0.75rem', marginLeft: '0.5rem', color: act.status === 'completed' ? '#166534' : 'inherit', fontWeight: act.status === 'completed' ? 600 : 400 }}>
                      [{act.status}]
                    </span>
                    {act.description && (
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                        {act.description}
                      </div>
                    )}
                    {act.location && (
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                        📍 {act.location}
                      </div>
                    )}
                    {act.status === 'completed' && act.completed_at && (
                      <div style={{ fontSize: '0.72rem', color: 'var(--color-ink-muted)', marginTop: '0.2rem' }}>
                        Completed: {new Date(act.completed_at).toLocaleDateString()} {new Date(act.completed_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} ({householdTimezone})
                        {act.purge_eligible_at && (
                          <span> &bull; Retention Expiry: {new Date(act.purge_eligible_at).toLocaleDateString()}</span>
                        )}
                      </div>
                    )}
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <span className="assistant-badge" style={{ background: '#e2ede8', color: '#163329' }}>
                      v{act.version}
                    </span>
                    <button
                      type="button"
                      className="assistant-btn-secondary"
                      style={{ fontSize: '0.75rem', padding: '0.2rem 0.4rem', marginLeft: '0.5rem' }}
                      onClick={() => handleInspectProgress(act.id)}
                    >
                      {inspectingActivityId === act.id ? 'Hide Progress' : 'Progress'}
                    </button>
                    {activityViewMode === 'archive' && act.status === 'completed' && (
                      <button
                        type="button"
                        className="assistant-btn-primary"
                        style={{ fontSize: '0.75rem', padding: '0.2rem 0.5rem', marginLeft: '0.5rem' }}
                        disabled={reopeningActivityId === act.id}
                        onClick={() => handleReopenArchivedActivity(act)}
                      >
                        {reopeningActivityId === act.id ? 'Reopening...' : 'Reopen'}
                      </button>
                    )}
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)', marginTop: '0.2rem' }}>
                      {act.scheduled_date
                        ? `Date: ${act.scheduled_date}`
                        : act.scheduled_start
                        ? `Time: ${new Date(act.scheduled_start).toLocaleTimeString()}`
                        : 'Unscheduled'}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Progress Details Inspection Modal/Section */}
          {inspectingActivityId && (
            <div style={{ marginTop: '1rem', padding: '0.75rem', background: 'var(--color-warm-muted)', borderRadius: 4, border: '1px solid var(--color-warm-border)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <h4 style={{ margin: 0, fontSize: '0.875rem' }}>Progress & Lifecycle Summary</h4>
                <button
                  type="button"
                  className="assistant-btn-secondary"
                  style={{ fontSize: '0.75rem', padding: '0.15rem 0.35rem' }}
                  onClick={() => {
                    setInspectingActivityId(null)
                    setProgressDetails(null)
                  }}
                >
                  Close
                </button>
              </div>

              {isLoadingProgress ? (
                <p style={{ fontSize: '0.8125rem', color: 'var(--color-ink-muted)' }}>Loading progress data...</p>
              ) : progressDetails ? (
                <div style={{ marginTop: '0.5rem', fontSize: '0.8125rem' }}>
                  <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
                    <div>Total Duration: <strong>{progressDetails.summary.total_duration_minutes} mins</strong></div>
                    <div>Total Count: <strong>{progressDetails.summary.total_count} {progressDetails.summary.count_unit || ''}</strong></div>
                    <div>Active Reports: <strong>{progressDetails.summary.active_reports_count}</strong></div>
                    <div>Status: <strong>{progressDetails.summary.is_completed ? 'Completed' : 'Active'}</strong></div>
                  </div>

                  <h5 style={{ margin: '0.5rem 0 0.25rem 0', fontSize: '0.75rem', textTransform: 'uppercase' }}>Reports History ({progressDetails.reports.length})</h5>
                  {progressDetails.reports.length === 0 ? (
                    <p style={{ fontStyle: 'italic', color: 'var(--color-ink-muted)', margin: 0 }}>No progress reports recorded yet.</p>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem' }}>
                      {progressDetails.reports.map((r) => (
                        <div key={r.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '0.25rem', background: '#fff', borderRadius: 3, border: '1px solid var(--color-warm-border)', fontSize: '0.75rem' }}>
                          <div>
                            <strong>+{r.amount} {r.unit}</strong> ({r.progress_kind}) {r.note ? `— "${r.note}"` : ''}
                          </div>
                          <div>
                            <span className={`assistant-badge ${r.status === 'active' ? 'badge-review' : 'badge-rejected'}`}>{r.status}</span>
                            <span style={{ color: 'var(--color-ink-muted)', marginLeft: '0.5rem' }}>v{r.version}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : null}
            </div>
          )}
        </div>
      )}
    </section>
  )
}

function CreateProposalView({
  preview,
  timezone,
}: {
  preview: CreateActivityPreview
  timezone: string
}) {
  return (
    <table className="assistant-diff-table">
      <tbody>
        <tr>
          <th>Title</th>
          <td>
            <span className="assistant-diff-new">{preview.title}</span>
          </td>
        </tr>
        {preview.description && (
          <tr>
            <th>Description</th>
            <td>{preview.description}</td>
          </tr>
        )}
        {preview.location && (
          <tr>
            <th>Location</th>
            <td>{preview.location}</td>
          </tr>
        )}
        <tr>
          <th>Schedule</th>
          <td>
            {preview.scheduled_date && (
              <span>Date: <strong>{preview.scheduled_date}</strong> (All-day)</span>
            )}
            {preview.scheduled_start && (
              <span>
                Start: <strong>
                  {(() => {
                    try {
                      const d = new Date(preview.scheduled_start)
                      return (
                        <>
                          {d.toLocaleDateString(undefined, {
                            timeZone: timezone || undefined,
                            weekday: 'short',
                            year: 'numeric',
                            month: 'short',
                            day: 'numeric',
                          })}{' '}
                          {d.toLocaleTimeString(undefined, {
                            timeZone: timezone || undefined,
                            hour: 'numeric',
                            minute: '2-digit',
                            second: '2-digit',
                          })}
                        </>
                      )
                    } catch {
                      return preview.scheduled_start
                    }
                  })()}
                </strong>{' '}
                ({timezone})
              </span>
            )}
            {preview.duration_minutes && (
              <span> &bull; Duration: {preview.duration_minutes} mins</span>
            )}
            {!preview.scheduled_date && !preview.scheduled_start && (
              <span style={{ fontStyle: 'italic', color: 'var(--color-ink-muted)' }}>Unscheduled</span>
            )}
          </td>
        </tr>
        {preview.unresolved_constraints && preview.unresolved_constraints.length > 0 && (
          <tr>
            <th>Notes / Unresolved</th>
            <td>
              {preview.unresolved_constraints.map((uc, i) => (
                <div key={i} style={{ fontSize: '0.75rem', color: '#b45309' }}>
                  ⚠️ {uc.constraint_type}: &quot;{uc.raw_expression}&quot; ({uc.reason})
                </div>
              ))}
            </td>
          </tr>
        )}
        <tr>
          <th>Subject</th>
          <td style={{ textTransform: 'capitalize' }}>{preview.subject_type}</td>
        </tr>
      </tbody>
    </table>
  )
}

function UpdateProposalView({
  preview,
  timezone,
}: {
  preview: UpdateActivityPreview
  timezone: string
}) {
  const changes = preview.proposed_changes
  const before = preview.before_state
  const clearFields = preview.clear_fields

  return (
    <table className="assistant-diff-table">
      <tbody>
        <tr>
          <th>Target Activity</th>
          <td>
            <code>{preview.target_activity_id}</code> (v{preview.target_version})
          </td>
        </tr>
        {Object.entries(changes).map(([k, newVal]) => {
          const oldVal = before[k]
          let displayNew = String(newVal)
          let displayOld = oldVal !== undefined ? String(oldVal) : '—'
          if (k.includes('start') || k.includes('end')) {
            try {
              if (newVal) {
                const dn = new Date(String(newVal))
                displayNew = `${dn.toLocaleDateString(undefined, { timeZone: timezone || undefined, weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })} ${dn.toLocaleTimeString(undefined, { timeZone: timezone || undefined })} (${timezone})`
              }
              if (oldVal) {
                const do_ = new Date(String(oldVal))
                displayOld = `${do_.toLocaleDateString(undefined, { timeZone: timezone || undefined, weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })} ${do_.toLocaleTimeString(undefined, { timeZone: timezone || undefined })} (${timezone})`
              }
            } catch {
              // fallback
            }
          }
          return (
            <tr key={k}>
              <th style={{ textTransform: 'capitalize' }}>{k.replace('_', ' ')}</th>
              <td>
                <span className="assistant-diff-old">{displayOld}</span> &rarr;{' '}
                <span className="assistant-diff-new">{displayNew}</span>
              </td>
            </tr>
          )
        })}
        {clearFields.map((field) => (
          <tr key={field}>
            <th style={{ textTransform: 'capitalize' }}>{field.replace('_', ' ')}</th>
            <td>
              <span className="assistant-diff-old">{String(before[field] ?? 'Set')}</span> &rarr;{' '}
              <span style={{ color: 'var(--color-error-text)', fontStyle: 'italic' }}>[Field Cleared]</span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ReportProgressProposalView({
  preview,
  timezone,
}: {
  preview: ReportProgressPreview
  timezone: string
}) {
  return (
    <table className="assistant-diff-table">
      <tbody>
        <tr>
          <th>Target Activity</th>
          <td>
            <strong>{preview.activity_title}</strong>{' '}
            <span style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
              (v{preview.target_version})
            </span>
          </td>
        </tr>
        <tr>
          <th>Progress Kind</th>
          <td style={{ textTransform: 'capitalize' }}>{preview.progress_kind}</td>
        </tr>
        <tr>
          <th>Self-Reported Amount</th>
          <td>
            <strong style={{ color: '#16a34a' }}>
              +{preview.amount} {preview.unit}
            </strong>
          </td>
        </tr>
        <tr>
          <th>Current &rarr; Projected Total</th>
          <td>
            {preview.progress_kind === 'duration' ? (
              <span>
                {preview.current_total_duration} mins &rarr;{' '}
                <strong style={{ color: '#16a34a' }}>{preview.new_total_duration} mins</strong>
              </span>
            ) : (
              <span>
                {preview.current_total_count} {preview.unit} &rarr;{' '}
                <strong style={{ color: '#16a34a' }}>
                  {preview.new_total_count} {preview.unit}
                </strong>
              </span>
            )}
          </td>
        </tr>
        {preview.note && (
          <tr>
            <th>Note</th>
            <td>{preview.note}</td>
          </tr>
        )}
        <tr>
          <th>Occurrence Time</th>
          <td>
            {new Date(preview.occurrence_time).toLocaleTimeString()} ({timezone})
          </td>
        </tr>
      </tbody>
    </table>
  )
}

function CorrectProgressProposalView({
  preview,
}: {
  preview: CorrectProgressPreview
  timezone?: string
}) {
  return (
    <table className="assistant-diff-table">
      <tbody>
        <tr>
          <th>Target Activity</th>
          <td>
            <strong>{preview.activity_title}</strong>
          </td>
        </tr>
        <tr>
          <th>Correction Of Report</th>
          <td>
            <code>{preview.target_report_id}</code> (v{preview.report_expected_version})
          </td>
        </tr>
        <tr>
          <th>Report Amount</th>
          <td>
            <span className="assistant-diff-old">
              {preview.original_amount} {preview.unit}
            </span>{' '}
            &rarr;{' '}
            <span className="assistant-diff-new">
              {preview.corrected_amount} {preview.unit}
            </span>
          </td>
        </tr>
        <tr>
          <th>Projected New Total</th>
          <td>
            {preview.progress_kind === 'duration' ? (
              <strong>{preview.new_total_duration} mins</strong>
            ) : (
              <strong>
                {preview.new_total_count} {preview.unit}
              </strong>
            )}
          </td>
        </tr>
        {preview.correction_reason && (
          <tr>
            <th>Reason</th>
            <td>{preview.correction_reason}</td>
          </tr>
        )}
      </tbody>
    </table>
  )
}

function CompleteActivityProposalView({
  preview,
  timezone,
}: {
  preview: CompleteActivityPreview
  timezone: string
}) {
  return (
    <table className="assistant-diff-table">
      <tbody>
        <tr>
          <th>Target Activity</th>
          <td>
            <strong>{preview.activity_title}</strong>{' '}
            <span style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
              (v{preview.target_version})
            </span>
          </td>
        </tr>
        <tr>
          <th>Status Transition</th>
          <td>
            <span className="assistant-diff-old">[{preview.previous_status}]</span> &rarr;{' '}
            <span className="assistant-diff-new">[completed]</span>
          </td>
        </tr>
        <tr>
          <th>Completion Time</th>
          <td>
            {new Date(preview.completion_time).toLocaleTimeString()} ({timezone})
          </td>
        </tr>
      </tbody>
    </table>
  )
}

function ReopenActivityProposalView({
  preview,
}: {
  preview: ReopenActivityPreview
  timezone?: string
}) {
  return (
    <table className="assistant-diff-table">
      <tbody>
        <tr>
          <th>Target Activity</th>
          <td>
            <strong>{preview.activity_title}</strong>{' '}
            <span style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
              (v{preview.target_version})
            </span>
          </td>
        </tr>
        <tr>
          <th>Status Transition</th>
          <td>
            <span className="assistant-diff-old">[{preview.previous_status}]</span> &rarr;{' '}
            <span className="assistant-diff-new">[{preview.target_status}]</span>
          </td>
        </tr>
      </tbody>
    </table>
  )
}
