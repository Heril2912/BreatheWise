import { useConversationCoordinator } from './useConversationCoordinator'
import './ContinuousCaptureSection.css'

interface ContinuousCaptureSectionProps {
  householdId: string
  onActivityApplied?: () => void | Promise<void>
}

export function ContinuousCaptureSection({
  householdId,
  onActivityApplied,
}: ContinuousCaptureSectionProps) {
  const {
    state,
    session,
    messages,
    audioLevel,
    error,
    pendingRecovery,
    startConversation,
    endConversation,
    pauseMicrophone,
    resumeMicrophone,
    setAskBeforeSaving,
    retryPendingTurn,
    reconcileSession,
    clearError,
  } = useConversationCoordinator({
    householdId,
    onActivityApplied,
  })

  const isActive =
    state !== 'idle' && state !== 'ended' && state !== 'error'
  const isBusy =
    state === 'starting' ||
    state === 'capturing' ||
    state === 'transcribing' ||
    state === 'processing' ||
    state === 'updating_preference'

  return (
    <section
      className="continuous-capture-box"
      aria-label="Continuous Conversation Diagnostic"
    >
      <div className="continuous-capture-header">
        <strong>Continuous Conversation (Phase 6B.2)</strong>
        <span className="badge" data-testid="coordinator-state">
          State: {state}
        </span>
      </div>

      <p className="continuous-capture-notice">
        Conversation test: clear task instructions save automatically unless Ask
        before saving changes is enabled. Spoken replies will be added in Phase
        6C.
      </p>

      <div className="continuous-capture-controls">
        {!isActive ? (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => void startConversation()}
          >
            Start conversation
          </button>
        ) : (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => void endConversation()}
          >
            End conversation
          </button>
        )}

        {(state === 'listening' || state === 'capturing') && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={pauseMicrophone}
          >
            Pause microphone
          </button>
        )}

        {state === 'paused' && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={resumeMicrophone}
          >
            Resume microphone
          </button>
        )}

        {session && (
          <label className="continuous-capture-toggle">
            <input
              type="checkbox"
              checked={session.ask_before_saving}
              disabled={isBusy || state === 'recovering'}
              onChange={(e) => void setAskBeforeSaving(e.target.checked)}
            />{' '}
            Ask before saving changes
          </label>
        )}
      </div>

      <div className="continuous-capture-meter" aria-label="Microphone activity">
        <div
          className="continuous-capture-meter-fill"
          style={{ width: `${Math.round(audioLevel * 100)}%` }}
        />
      </div>

      {error && (
        <div className="continuous-capture-error" role="alert">
          <span>{error}</span>{' '}
          {pendingRecovery && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void retryPendingTurn()}
            >
              Retry turn
            </button>
          )}{' '}
          {session && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void reconcileSession()}
            >
              Reconcile
            </button>
          )}{' '}
          <button type="button" className="btn btn-link" onClick={clearError}>
            Dismiss
          </button>
        </div>
      )}

      {messages.length > 0 && (
        <ul className="continuous-capture-list">
          {messages.map((m) => (
            <li key={m.id}>
              <strong>{m.role === 'user' ? 'You' : 'Assistant'}:</strong>{' '}
              <span>{m.text}</span>
              {m.resultKind && (
                <span className="badge" style={{ marginLeft: '0.4rem' }}>
                  {m.resultKind}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
