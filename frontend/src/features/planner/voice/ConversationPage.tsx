import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import {
  useConversationCoordinator,
  type ConversationMessageItem,
  type CoordinatorState,
} from './useConversationCoordinator'
import { VoiceOrb, type VoiceOrbVariant } from './VoiceOrb'
import './ConversationPage.css'

interface ConversationPageProps {
  householdId: string
  householdName: string
  onBack: () => void
}

function mapOrbVariant(
  coordState: CoordinatorState,
  speechState: string
): VoiceOrbVariant {
  if (speechState === 'playing') return 'speaking'
  if (speechState === 'generating') return 'processing'
  switch (coordState) {
    case 'listening':
      return 'listening'
    case 'capturing':
      return 'capturing'
    case 'transcribing':
    case 'processing':
    case 'starting':
    case 'updating_preference':
      return 'processing'
    case 'paused':
      return 'paused'
    case 'error':
    case 'recovering':
      return 'error'
    case 'ended':
      return 'ended'
    default:
      return 'idle'
  }
}

function getStatusCopy(
  coordState: CoordinatorState,
  speechState: string
): { primary: string; supporting: string } {
  if (speechState === 'generating') {
    return {
      primary: 'Preparing spoken reply…',
      supporting: 'Microphone is paused while speech is generated.',
    }
  }
  if (speechState === 'playing') {
    return {
      primary: 'Speaking',
      supporting: 'Use Stop response or speak to interrupt.',
    }
  }
  switch (coordState) {
    case 'starting':
      return {
        primary: 'Starting conversation…',
        supporting: 'Connecting session and microphone.',
      }
    case 'listening':
      return {
        primary: 'Listening',
        supporting: 'Speak naturally when you are ready.',
      }
    case 'capturing':
      return {
        primary: 'Listening to you…',
        supporting: 'Pause briefly when you finish speaking.',
      }
    case 'transcribing':
      return {
        primary: 'Transcribing',
        supporting: 'Microphone is paused while audio is transcribed.',
      }
    case 'processing':
      return {
        primary: 'Working on that',
        supporting: 'Checking your plan and household context.',
      }
    case 'updating_preference':
      return {
        primary: 'Updating preference',
        supporting: 'Saving confirmation setting.',
      }
    case 'paused':
      return {
        primary: 'Microphone paused',
        supporting: 'Resume microphone when you are ready to continue.',
      }
    case 'recovering':
      return {
        primary: 'Checking whether that was saved',
        supporting: 'Retry or reconcile the last turn before continuing.',
      }
    case 'error':
      return {
        primary: 'Unable to continue',
        supporting: 'Check the message below to recover or restart.',
      }
    case 'ended':
      return {
        primary: 'Conversation ended',
        supporting: 'Saved activities remain in your planner.',
      }
    default:
      return {
        primary: 'What would you like to plan?',
        supporting: 'Clear task instructions save automatically.',
      }
  }
}

function getAppliedLabel(operation?: string): string {
  switch (operation) {
    case 'update_activity':
      return 'Updated'
    case 'cancel_activity':
      return 'Cancelled'
    case 'complete_activity':
      return 'Completed'
    case 'reopen_activity':
      return 'Reopened'
    case 'report_progress':
    case 'correct_progress':
      return 'Recorded'
    default:
      return 'Saved'
  }
}

function renderTaskSummary(m: ConversationMessageItem) {
  if (m.role !== 'assistant' || !m.resultKind) return null

  if (m.resultKind === 'applied' && m.applyResult) {
    const op =
      m.interpretationResult?.result_kind === 'proposal_preview'
        ? m.interpretationResult.operation
        : null
    const proposed =
      op && 'proposed_changes' in op
        ? (op.proposed_changes as Record<string, unknown>)
        : null
    const before =
      op && 'before_state' in op
        ? (op.before_state as Record<string, unknown>)
        : null
    const opTitle =
      (op && 'title' in op && typeof op.title === 'string' ? op.title : null) ??
      (op && 'activity_title' in op && typeof op.activity_title === 'string'
        ? op.activity_title
        : null) ??
      (proposed && typeof proposed.title === 'string' ? proposed.title : null) ??
      (before && typeof before.title === 'string' ? before.title : null)
    const opDate =
      (op && 'scheduled_date' in op && op.scheduled_date
        ? String(op.scheduled_date)
        : null) ??
      (proposed && typeof proposed.scheduled_date === 'string'
        ? proposed.scheduled_date
        : null) ??
      (before && typeof before.scheduled_date === 'string'
        ? before.scheduled_date
        : null)
    return (
      <div className="conv-summary conv-summary--saved">
        <span className="conv-summary-label">
          <svg
            width="12"
            height="12"
            viewBox="0 0 16 16"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <polyline points="3.5 8.5 6.5 11.5 12.5 4.5" />
          </svg>
          {getAppliedLabel(op?.operation)}
        </span>
        {(opTitle || opDate) && (
          <div>
            {opTitle}
            {opDate ? ` · ${opDate}` : ''}
          </div>
        )}
      </div>
    )
  }

  if (m.resultKind === 'clarify') {
    return (
      <div className="conv-summary">
        <span className="conv-summary-label">Awaiting your reply</span>
      </div>
    )
  }

  if (
    m.resultKind === 'awaiting_confirmation' &&
    m.interpretationResult?.result_kind === 'proposal_preview'
  ) {
    return (
      <div className="conv-summary">
        <span className="conv-summary-label">Not saved yet · Awaiting confirmation</span>
        <div>{m.interpretationResult.notice}</div>
      </div>
    )
  }

  if (
    m.resultKind === 'query_result' &&
    m.interpretationResult?.result_kind === 'query_result'
  ) {
    const matches = m.interpretationResult.matching_activities
    const total = m.interpretationResult.total_matches
    const isTruncated = m.interpretationResult.is_truncated
    return (
      <div className="conv-summary">
        <span className="conv-summary-label">
          {total} {total === 1 ? 'activity' : 'activities'}
          {isTruncated ? ` (showing ${matches.length})` : ''}
        </span>
        {matches.length > 0 && (
          <ul className="conv-summary-list">
            {matches.slice(0, 5).map((a) => (
              <li key={a.id}>
                <strong>{a.title}</strong>
                {a.scheduled_start
                  ? ` · ${new Date(a.scheduled_start).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}`
                  : a.scheduled_date
                    ? ` · ${a.scheduled_date} (All day)`
                    : ' · Not scheduled'}
                {a.status !== 'planned' ? ` (${a.status.replace('_', ' ')})` : ''}
              </li>
            ))}
          </ul>
        )}
      </div>
    )
  }

  return null
}

export function ConversationPage({
  householdId,
  householdName,
  onBack,
}: ConversationPageProps) {
  const {
    state,
    session,
    messages,
    audioLevel,
    audioPitch,
    captureState,
    captureDiagnostics,
    error,
    pendingRecovery,
    speechState,
    isSpeakerMuted,
    speechError,
    activeCaption,
    startConversation,
    endConversation,
    pauseMicrophone,
    resumeMicrophone,
    setAskBeforeSaving,
    retryPendingTurn,
    reconcileSession,
    submitTypedTurn,
    toggleSpeakerMute,
    stopSpeaking,
    retrySpeechPlayback,
    acquireSuspension,
    releaseSuspension,
    clearError,
  } = useConversationCoordinator({ householdId })

  const [isComposerOpen, setIsComposerOpen] = useState(false)
  const [draftText, setDraftText] = useState('')
  const [showLatestBtn, setShowLatestBtn] = useState(false)
  const composerRef = useRef<HTMLTextAreaElement | null>(null)
  const bottomRef = useRef<HTMLDivElement | null>(null)
  const isNearBottomRef = useRef(true)

  useEffect(() => {
    const handleScroll = () => {
      const dist =
        document.documentElement.scrollHeight -
        window.scrollY -
        window.innerHeight
      const near = dist < 120
      isNearBottomRef.current = near
      if (near) setShowLatestBtn(false)
    }
    window.addEventListener('scroll', handleScroll, { passive: true })
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  useEffect(() => {
    if (messages.length === 0) return
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (isNearBottomRef.current) {
      bottomRef.current?.scrollIntoView({
        behavior: reduced ? 'auto' : 'smooth',
        block: 'end',
      })
    } else {
      setShowLatestBtn(true)
    }
  }, [messages.length])

  const openComposer = () => {
    acquireSuspension('typed')
    setIsComposerOpen(true)
    requestAnimationFrame(() => composerRef.current?.focus())
  }

  const closeComposerAndResumeVoice = () => {
    setIsComposerOpen(false)
    releaseSuspension('typed')
  }

  const handleTypedSubmit = async () => {
    const trimmed = draftText.trim()
    if (!trimmed || state === 'processing') return
    const ok = await submitTypedTurn(trimmed)
    if (ok) {
      setDraftText('')
    }
  }

  const handleComposerKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing || e.keyCode === 229) return
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      void handleTypedSubmit()
    }
  }

  const isActive = state !== 'idle' && state !== 'ended' && state !== 'error'
  const isBusy =
    state === 'starting' ||
    state === 'capturing' ||
    state === 'transcribing' ||
    state === 'processing' ||
    state === 'updating_preference'

  const orbVariant = mapOrbVariant(state, speechState)
  const { primary, supporting } = getStatusCopy(state, speechState)

  const handleBack = () => {
    if (isActive) {
      void endConversation()
    }
    onBack()
  }

  return (
    <div className="conv-page">
      <header className="conv-header">
        <div className="conv-header-brand">
          <span className="conv-header-title">Conversation</span>
          <span className="conv-header-household" title={householdName}>
            · {householdName}
          </span>
        </div>
        <button type="button" className="conv-btn" onClick={handleBack}>
          Back to Planner
        </button>
      </header>

      <main
        className={`conv-stage ${messages.length > 0 ? 'conv-stage--active' : ''}`}
      >
        <VoiceOrb variant={orbVariant} level={audioLevel} pitch={audioPitch} />

        <div className="conv-status-block">
          <h1 className="conv-status-primary">{primary}</h1>
          <p className="conv-status-supporting">{supporting}</p>
        </div>

        {activeCaption && (
          <div className="conv-caption-bar" aria-live="off">
            {activeCaption.text}
          </div>
        )}

        {speechError && (
          <div className="conv-alert" role="alert">
            <span>Audio playback: {speechError}</span>
            <div className="conv-alert-actions">
              <button
                type="button"
                className="conv-btn"
                onClick={() => void retrySpeechPlayback()}
              >
                Play response
              </button>
              <button
                type="button"
                className="conv-btn"
                onClick={toggleSpeakerMute}
              >
                Mute speaker
              </button>
            </div>
          </div>
        )}

        {error && (
          <div className="conv-alert" role="alert">
            <span>{error}</span>
            <div className="conv-alert-actions">
              {pendingRecovery && (
                <button
                  type="button"
                  className="conv-btn"
                  onClick={() => void retryPendingTurn()}
                >
                  Retry turn
                </button>
              )}
              {session && (
                <button
                  type="button"
                  className="conv-btn"
                  onClick={() => void reconcileSession()}
                >
                  Reconcile
                </button>
              )}
              <button type="button" className="conv-btn" onClick={clearError}>
                Dismiss
              </button>
            </div>
          </div>
        )}

        {messages.length > 0 && (
          <section className="conv-history" aria-label="Conversation history">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`conv-msg conv-msg--${m.role}`}
              >
                <span className="conv-msg-role">
                  {m.role === 'user'
                    ? m.provenance === 'typed'
                      ? 'You · Typed'
                      : 'You'
                    : 'BreatheWise'}
                </span>
                <div className="conv-msg-bubble">
                  <div>{m.text}</div>
                  {renderTaskSummary(m)}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </section>
        )}

        {showLatestBtn && (
          <button
            type="button"
            className="conv-btn conv-latest-btn"
            onClick={() => {
              bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
              setShowLatestBtn(false)
            }}
          >
            Latest
          </button>
        )}
      </main>

      <footer className="conv-dock">
        <div className="conv-dock-inner">
          <div className="conv-dock-actions">
            {!isActive ? (
              <button
                type="button"
                className="conv-btn conv-btn--primary"
                onClick={() => void startConversation()}
              >
                Start conversation
              </button>
            ) : (
              <button
                type="button"
                className="conv-btn conv-btn--primary"
                onClick={() => void endConversation()}
              >
                End conversation
              </button>
            )}

            {(state === 'listening' || state === 'capturing') && (
              <button
                type="button"
                className="conv-btn"
                onClick={pauseMicrophone}
              >
                Pause mic
              </button>
            )}

            {state === 'paused' &&
              speechState !== 'playing' &&
              speechState !== 'generating' && (
                <button
                  type="button"
                  className="conv-btn"
                  onClick={resumeMicrophone}
                >
                  Resume mic
                </button>
              )}

            {(speechState === 'generating' || speechState === 'playing') && (
              <button
                type="button"
                className="conv-btn"
                onClick={stopSpeaking}
              >
                Stop response
              </button>
            )}

            <button
              type="button"
              className="conv-btn"
              aria-pressed={isSpeakerMuted}
              onClick={toggleSpeakerMute}
            >
              {isSpeakerMuted ? 'Unmute speaker' : 'Mute speaker'}
            </button>

            {!isComposerOpen ? (
              <button
                type="button"
                className="conv-btn"
                onClick={openComposer}
              >
                Type instead
              </button>
            ) : (
              <button
                type="button"
                className="conv-btn"
                onClick={closeComposerAndResumeVoice}
              >
                Resume voice
              </button>
            )}
          </div>

          {isComposerOpen && (
            <div className="conv-composer">
              <textarea
                ref={composerRef}
                className="conv-composer-input"
                aria-label="Type a message"
                placeholder="Type what you would like to plan… (Enter to send, Shift+Enter for new line)"
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                onKeyDown={handleComposerKeyDown}
                rows={2}
              />
              <button
                type="button"
                className="conv-btn conv-btn--primary"
                disabled={!draftText.trim() || state === 'processing' || state === 'recovering'}
                onClick={() => void handleTypedSubmit()}
              >
                Send
              </button>
            </div>
          )}

          <div className="conv-dock-pref">
            <label>
              <input
                type="checkbox"
                checked={session?.ask_before_saving ?? false}
                disabled={!session || isBusy || state === 'recovering'}
                onChange={(e) => void setAskBeforeSaving(e.target.checked)}
              />
              Ask before saving changes
            </label>
            <span className="conv-dock-pref-note">
              {session
                ? session.ask_before_saving
                  ? 'Changes will ask for confirmation first.'
                  : 'Clear task instructions save automatically.'
                : 'Available once conversation starts.'}
            </span>
          </div>

          <details className="conv-diag">
            <summary>Audio diagnostics</summary>
            <div className="conv-diag-grid">
              <span>Capture: {captureState}</span>
              <span>Track: {captureDiagnostics.trackState}</span>
              <span>AudioContext: {captureDiagnostics.audioContextState}</span>
              <span>
                Level: {captureDiagnostics.inputLevel} /{' '}
                {captureDiagnostics.threshold}
              </span>
              <span>
                Speech: {captureDiagnostics.speechDetected ? 'yes' : 'no'}
              </span>
              <span>Silence: {captureDiagnostics.trailingSilenceMs}ms</span>
              <span>
                Finalized: {captureDiagnostics.finalizationReason ?? 'none'}
              </span>
              <span>
                Blob:{' '}
                {captureDiagnostics.lastBlobSize !== null
                  ? `${captureDiagnostics.lastBlobSize}B (${captureDiagnostics.lastBlobMime})`
                  : 'none'}
              </span>
            </div>
          </details>
        </div>
      </footer>
    </div>
  )
}
