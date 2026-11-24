/**
 * SpeechPlaybackControls Component (Phase 5B.2 & 5C.1).
 *
 * Compact accessible playback controls for assistant speech responses.
 * Provides:
 * - Play / Replay button with truthful states:
 *   - "▶ Play" (fresh synthesis needed)
 *   - "🔁 Replay" (in-memory audio cached and unexpired)
 *   - "⏹ Stop" (playing)
 *   - "Synthesizing audio..." (loading)
 * - Stop button
 * - Mute / Unmute button
 * - Truthful status announcement pill:
 *   - "Generating audio..."
 *   - "Playing audio"
 *   - "Replay available (cached)"
 *   - "Replay expired — fresh synthesis required"
 *   - "Muted"
 *   - "Voice available"
 * - Optional collapsible details disclosure showing:
 *   - Response kind / Reference ID
 *   - Cached audio size (kB) and duration (s)
 *   - Replay window status / TTL
 * - Dismissible error banner for speech-specific errors (does not disrupt visible cards)
 */

import React, { useState } from 'react'
import type { SpeechMetadata } from '../../../api/assistant'
import type { ReplayBufferInfo, SpeechPlaybackState } from './useSpeechPlayer'
import './SpeechPlaybackControls.css'

export interface SpeechPlaybackControlsProps {
  speech: SpeechMetadata | null | undefined
  responseId?: string
  playbackState: SpeechPlaybackState
  isMuted: boolean
  activeSpeechId: string | null
  error: string | null
  replayInfo?: ReplayBufferInfo | null
  isReplayCached?: boolean
  isRecording?: boolean
  onPlay: (speech: SpeechMetadata, responseId?: string) => Promise<void>
  onStop: () => void
  onToggleMute: () => void
  onClearError?: () => void
}

export const SpeechPlaybackControls: React.FC<SpeechPlaybackControlsProps> = ({
  speech,
  responseId,
  playbackState,
  isMuted,
  activeSpeechId,
  error,
  replayInfo,
  isReplayCached = false,
  isRecording = false,
  onPlay,
  onStop,
  onToggleMute,
  onClearError,
}) => {
  const [showDetails, setShowDetails] = useState(false)

  if (!speech || !speech.text) {
    return null
  }

  const currentId = responseId || speech.reference_id || speech.text.slice(0, 32)
  const isThisActive = activeSpeechId === currentId
  const isGenerating = isThisActive && playbackState === 'generating'
  const isPlaying = isThisActive && playbackState === 'playing'

  // Has valid unexpired in-memory audio
  const hasValidReplay = Boolean(
    isReplayCached &&
    replayInfo &&
    replayInfo.responseId === currentId &&
    !replayInfo.isExpired
  )

  // Replay expired indicator
  const isBufferExpired = Boolean(
    replayInfo &&
    replayInfo.responseId === currentId &&
    replayInfo.isExpired
  )

  const handlePlayClick = () => {
    if (isPlaying) {
      onStop()
    } else {
      onPlay(speech, currentId)
    }
  }

  return (
    <div className="speech-controls-container" aria-label="Speech playback controls">
      <div className="speech-controls-bar">
        {/* Play / Replay / Stop Toggle Button */}
        <button
          type="button"
          className={`speech-btn ${isPlaying ? 'speech-btn-stop' : 'speech-btn-play'}`}
          onClick={handlePlayClick}
          disabled={isGenerating || isRecording || isMuted}
          title={
            isMuted
              ? 'Muted - Unmute to play'
              : isRecording
              ? 'Cannot play while recording'
              : isPlaying
              ? 'Stop playback'
              : hasValidReplay
              ? 'Replay in-memory audio'
              : 'Listen to assistant response'
          }
          aria-label={isPlaying ? 'Stop audio' : hasValidReplay ? 'Replay audio' : 'Play audio'}
        >
          {isGenerating ? (
            <span className="speech-spinner" aria-hidden="true" />
          ) : isPlaying ? (
            '⏹ Stop'
          ) : hasValidReplay ? (
            '🔁 Replay'
          ) : (
            '▶ Play'
          )}
        </button>

        {/* Separate Stop button when playing */}
        {isPlaying && (
          <button
            type="button"
            className="speech-btn speech-btn-secondary"
            onClick={onStop}
            title="Stop playback"
            aria-label="Stop audio"
          >
            Stop
          </button>
        )}

        {/* Mute / Unmute Button */}
        <button
          type="button"
          className={`speech-btn speech-btn-secondary ${isMuted ? 'speech-btn-muted' : ''}`}
          onClick={onToggleMute}
          title={isMuted ? 'Unmute speech' : 'Mute speech'}
          aria-label={isMuted ? 'Unmute speech' : 'Mute speech'}
        >
          {isMuted ? '🔇 Unmute' : '🔊 Mute'}
        </button>

        {/* Playback Status Announcement */}
        <div className="speech-status-pill" aria-live="polite">
          {isGenerating && <span className="speech-text-generating">Synthesizing audio...</span>}
          {isPlaying && <span className="speech-text-playing">Playing audio</span>}
          {isMuted && <span className="speech-text-muted">Muted</span>}
          {!isGenerating && !isPlaying && !isMuted && hasValidReplay && (
            <span className="speech-text-replay">Replay ready (cached 24 kHz)</span>
          )}
          {!isGenerating && !isPlaying && !isMuted && isBufferExpired && (
            <span className="speech-text-expired">Replay expired — fresh synthesis required</span>
          )}
          {!isGenerating && !isPlaying && !isMuted && !hasValidReplay && !isBufferExpired && (
            <span className="speech-text-ready">Voice ready</span>
          )}
        </div>

        {/* Small Toggle for Buffer/Speech Details */}
        <button
          type="button"
          className="speech-details-toggle"
          onClick={() => setShowDetails((prev) => !prev)}
          title="Toggle audio buffer lifecycle details"
          aria-expanded={showDetails}
        >
          {showDetails ? 'Hide Info' : 'Info'}
        </button>
      </div>

      {/* Optional Details Disclosure */}
      {showDetails && (
        <div className="speech-details-box">
          <div className="speech-details-row">
            <span>Response Kind: <code>{speech.response_kind}</code></span>
            <span>Voice: <code>{speech.voice}</code></span>
            <span>Speed: <code>{speech.speed}x</code></span>
          </div>
          {replayInfo && replayInfo.responseId === currentId && (
            <div className="speech-details-row">
              <span>Buffer: <code>{(replayInfo.audioSizeBytes / 1024).toFixed(1)} kB</code></span>
              <span>Duration: <code>~{replayInfo.durationSeconds.toFixed(1)}s</code></span>
              <span>
                Status:{' '}
                <strong style={{ color: hasValidReplay ? '#059669' : '#d97706' }}>
                  {hasValidReplay ? 'Active in memory' : 'Expired / Released'}
                </strong>
              </span>
            </div>
          )}
        </div>
      )}

      {/* Recoverable Speech Error Message */}
      {isThisActive && error && (
        <div className="speech-error-banner" role="alert">
          <span>{error}</span>
          {onClearError && (
            <button
              type="button"
              className="speech-error-dismiss"
              onClick={onClearError}
              aria-label="Dismiss speech error"
            >
              &times;
            </button>
          )}
        </div>
      )}
    </div>
  )
}
