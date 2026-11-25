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
    toggleSpeakerMute,
    stopSpeaking,
    retrySpeechPlayback,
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
        <strong>Continuous Conversation (Phase 6C)</strong>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <a
            href="/assistant/conversation"
            className="btn btn-secondary"
            onClick={(e) => {
              e.preventDefault()
              window.history.pushState({}, '', '/assistant/conversation')
              window.dispatchEvent(new PopStateEvent('popstate'))
            }}
          >
            Open Conversation
          </a>
          <span className="badge" data-testid="coordinator-state">
            State:{' '}
            {speechState === 'generating'
              ? 'generating_speech'
              : speechState === 'playing'
                ? 'speaking (interruption available)'
                : state}
          </span>
        </div>
      </div>

      <p className="continuous-capture-notice">
        Conversation test: clear task instructions save automatically unless Ask
        before saving changes is enabled. Assistant replies are spoken
        automatically when speaker output is enabled.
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

        {state === 'paused' && speechState !== 'playing' && speechState !== 'generating' && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={resumeMicrophone}
          >
            Resume microphone
          </button>
        )}

        <button
          type="button"
          className="btn btn-secondary"
          onClick={toggleSpeakerMute}
        >
          {isSpeakerMuted ? 'Unmute speaker' : 'Mute speaker'}
        </button>

        {(speechState === 'generating' || speechState === 'playing') && (
          <button
            type="button"
            className="btn btn-secondary"
            onClick={stopSpeaking}
          >
            Stop response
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

      {activeCaption && (
        <div className="continuous-capture-notice" aria-live="off">
          <strong>Caption ({activeCaption.status}):</strong> {activeCaption.text}
        </div>
      )}

      {speechError && (
        <div className="continuous-capture-error" role="alert">
          <span>Speech delivery: {speechError}</span>{' '}
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => void retrySpeechPlayback()}
          >
            Play response
          </button>
        </div>
      )}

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
