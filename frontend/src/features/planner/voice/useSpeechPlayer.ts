/**
 * useSpeechPlayer Hook (Phase 5B.2 & 5C.1).
 *
 * Manages native browser audio playback lifecycle for grounded assistant speech:
 * - Play, Stop, Replay, and Mute controls.
 * - Single-active audio element avoiding competing streams.
 * - Coordinated in-memory audio replay buffer with explicit TTL and byte limits (Phase 5C.1).
 *   Default TTL: 120 seconds (configurable via DEFAULT_REPLAY_WINDOW_MS).
 * - Bounded retained audio bytes: max 1 active audio buffer (max 5 MB WAV).
 * - Non-destructive expiry: if audio is actively playing when deadline passes,
 *   playback continues uninterrupted, and buffer is released cleanly once ended/stopped.
 * - Mutual exclusion with microphone: pauses/stops playback when recording starts.
 * - Resource cleanup: revokes object URLs and aborts requests on unmount, household switch, or expiry.
 * - Graceful browser play() rejection handling (e.g. autoplay permissions).
 */

import { useState, useRef, useEffect, useCallback } from 'react'
import { synthesizeSpeech, type SpeechMetadata } from '../../../api/assistant'
import { ApiError } from '../../../api/client'

export type SpeechPlaybackState =
  | 'idle'
  | 'generating'
  | 'playing'
  | 'stopped'
  | 'muted'
  | 'error'

export interface UseSpeechPlayerOptions {
  householdId: string
  isRecording?: boolean
  replayWindowMs?: number
}

export interface ReplayBufferInfo {
  responseId: string
  audioSizeBytes: number
  expiresAtMs: number
  isExpired: boolean
  durationSeconds: number
}

export interface UseSpeechPlayerReturn {
  state: SpeechPlaybackState
  isMuted: boolean
  activeSpeechId: string | null
  error: string | null
  replayInfo: ReplayBufferInfo | null
  isReplayAvailable: (responseId: string) => boolean
  play: (speech: SpeechMetadata, responseId?: string) => Promise<void>
  stop: () => void
  replay: () => Promise<void>
  toggleMute: () => void
  clearError: () => void
}

/** Default in-memory replay buffer window: 120 seconds (2 minutes). */
export const DEFAULT_REPLAY_WINDOW_MS = 120000

export function useSpeechPlayer({
  householdId,
  isRecording = false,
  replayWindowMs = DEFAULT_REPLAY_WINDOW_MS,
}: UseSpeechPlayerOptions): UseSpeechPlayerReturn {
  const [state, setState] = useState<SpeechPlaybackState>('idle')
  const [isMuted, setIsMuted] = useState<boolean>(false)
  const [error, setError] = useState<string | null>(null)
  const [activeSpeechId, setActiveSpeechId] = useState<string | null>(null)
  const [replayInfo, setReplayInfo] = useState<ReplayBufferInfo | null>(null)

  // Audio element and fetch management refs
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const activeAbortCtrl = useRef<AbortController | null>(null)
  const currentHouseholdRef = useRef<string>(householdId)
  const expiryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null)

  const cancelBrowserSpeech = useCallback(() => {
    utteranceRef.current = null
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel()
    }
  }, [])

  // Coordinated single-buffer memory ownership
  const bufferRef = useRef<{
    speech: SpeechMetadata
    responseId: string
    audioUrl: string
    audioSizeBytes: number
    durationSeconds: number
    expiresAtMs: number
  } | null>(null)

  // Track muted in a ref for callbacks
  const isMutedRef = useRef<boolean>(isMuted)
  useEffect(() => {
    isMutedRef.current = isMuted
  }, [isMuted])

  // Helper to release the active buffer safely
  const releaseBuffer = useCallback(() => {
    if (expiryTimerRef.current) {
      clearTimeout(expiryTimerRef.current)
      expiryTimerRef.current = null
    }
    if (bufferRef.current) {
      URL.revokeObjectURL(bufferRef.current.audioUrl)
      bufferRef.current = null
      setReplayInfo(null)
    }
  }, [])

  // Check if buffer for a response is still valid (unexpired)
  const isReplayAvailable = useCallback((responseId: string) => {
    if (!bufferRef.current) return false
    if (bufferRef.current.responseId !== responseId) return false
    return Date.now() < bufferRef.current.expiresAtMs
  }, [])

  // Handle scheduled expiry
  const handleExpiryTimeout = useCallback(() => {
    // If actively playing, do NOT interrupt playback! Buffer will release when ended/paused
    if (audioRef.current && !audioRef.current.paused) {
      if (bufferRef.current) {
        setReplayInfo({
          responseId: bufferRef.current.responseId,
          audioSizeBytes: bufferRef.current.audioSizeBytes,
          expiresAtMs: bufferRef.current.expiresAtMs,
          isExpired: true,
          durationSeconds: bufferRef.current.durationSeconds,
        })
      }
      return
    }
    // Otherwise release immediately
    releaseBuffer()
  }, [releaseBuffer])

  // Initialize audio element once
  useEffect(() => {
    const audio = new Audio()
    audio.preload = 'auto'

    const handleEnded = () => {
      setState('stopped')
      // If buffer expired while playing, release now that playback finished
      if (bufferRef.current && Date.now() >= bufferRef.current.expiresAtMs) {
        releaseBuffer()
      }
    }

    const handlePause = () => {
      setState((prev) => (prev === 'playing' ? 'stopped' : prev))
      // If buffer expired while playing, release now that playback paused/stopped
      if (bufferRef.current && Date.now() >= bufferRef.current.expiresAtMs) {
        releaseBuffer()
      }
    }

    const handleError = () => {
      setError('Audio playback failed in browser.')
      setState('error')
    }

    audio.addEventListener('ended', handleEnded)
    audio.addEventListener('pause', handlePause)
    audio.addEventListener('error', handleError)

    audioRef.current = audio

    return () => {
      audio.removeEventListener('ended', handleEnded)
      audio.removeEventListener('pause', handlePause)
      audio.removeEventListener('error', handleError)
      audio.pause()
      audio.src = ''
      audioRef.current = null
    }
  }, [releaseBuffer])

  // Stop playback when recording starts (microphone mutual exclusion)
  useEffect(() => {
    if (isRecording) {
      if (audioRef.current) {
        audioRef.current.pause()
        audioRef.current.currentTime = 0
      }
      if (activeAbortCtrl.current) {
        activeAbortCtrl.current.abort()
        activeAbortCtrl.current = null
      }
      cancelBrowserSpeech()
    }
  }, [isRecording, cancelBrowserSpeech])

  // Teardown / Cleanup on household switch
  useEffect(() => {
    if (currentHouseholdRef.current !== householdId) {
      currentHouseholdRef.current = householdId
      if (activeAbortCtrl.current) {
        activeAbortCtrl.current.abort()
        activeAbortCtrl.current = null
      }
      if (audioRef.current) {
        audioRef.current.pause()
        audioRef.current.currentTime = 0
        audioRef.current.src = ''
      }
      cancelBrowserSpeech()
      releaseBuffer()
      setActiveSpeechId(null)
      setError(null)
      setState('idle')
    }
  }, [householdId, releaseBuffer, cancelBrowserSpeech])

  // Cleanup on component unmount
  useEffect(() => {
    return () => {
      if (activeAbortCtrl.current) {
        activeAbortCtrl.current.abort()
        activeAbortCtrl.current = null
      }
      cancelBrowserSpeech()
      releaseBuffer()
    }
  }, [releaseBuffer, cancelBrowserSpeech])

  // Explicit Stop
  const stop = useCallback(() => {
    if (activeAbortCtrl.current) {
      activeAbortCtrl.current.abort()
      activeAbortCtrl.current = null
    }
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current.currentTime = 0
    }
    cancelBrowserSpeech()
    setState('stopped')
    // If buffer expired while playing, clean up on stop
    if (bufferRef.current && Date.now() >= bufferRef.current.expiresAtMs) {
      releaseBuffer()
    }
  }, [releaseBuffer, cancelBrowserSpeech])

  // Toggle Mute
  const toggleMute = useCallback(() => {
    setIsMuted((prev) => {
      const next = !prev
      if (next) {
        // When muting: stop any playing audio and abort in-flight generation
        if (audioRef.current) {
          audioRef.current.pause()
        }
        if (activeAbortCtrl.current) {
          activeAbortCtrl.current.abort()
          activeAbortCtrl.current = null
        }
        cancelBrowserSpeech()
        setState('muted')
      } else {
        // When unmuting: do NOT autoplay previously queued response
        setState((prevSt) => (prevSt === 'muted' ? 'stopped' : prevSt))
      }
      return next
    })
  }, [cancelBrowserSpeech])

  // Clear Error
  const clearError = useCallback(() => {
    setError(null)
    setState((prev) => (prev === 'error' ? 'idle' : prev))
  }, [])

  // Play Speech
  const play = useCallback(
    async (speech: SpeechMetadata, responseId?: string) => {
      if (isMutedRef.current) {
        setState('muted')
        return
      }
      if (isRecording) {
        setError('Cannot play audio while recording is in progress.')
        return
      }

      setError(null)
      const targetId = responseId || speech.reference_id || speech.text.slice(0, 32)

      // 1. Check if unexpired in-memory audio exists for this exact response
      if (
        bufferRef.current &&
        bufferRef.current.responseId === targetId &&
        Date.now() < bufferRef.current.expiresAtMs
      ) {
        // Instant Replay without network call
        try {
          if (audioRef.current) {
            audioRef.current.currentTime = 0
            setState('playing')
            await audioRef.current.play()
          }
        } catch {
          setState('stopped')
          setError('Browser blocked audio playback. Click Play to listen.')
        }
        return
      }

      // 2. Buffer expired or target response is new: release any stale buffer
      releaseBuffer()

      // Abort previous in-flight fetch
      if (activeAbortCtrl.current) {
        activeAbortCtrl.current.abort()
      }
      const abortCtrl = new AbortController()
      activeAbortCtrl.current = abortCtrl

      setActiveSpeechId(targetId)
      setState('generating')

      try {
        const wavBlob = await synthesizeSpeech(
          householdId,
          {
            text: speech.text,
            voice: speech.voice,
            speed: speech.speed,
          },
          abortCtrl.signal
        )

        // If supersession happened or muted while fetching, drop result safely
        if (abortCtrl.signal.aborted || isMutedRef.current || isRecording) {
          return
        }

        const objectUrl = URL.createObjectURL(wavBlob)

        // Stale-response and household-isolation guard:
        // If aborted, household switched, microphone recording began, or another response was requested while fetching,
        // revoke the created object URL immediately to prevent memory leak and do NOT start playback!
        if (
          abortCtrl.signal.aborted ||
          isMutedRef.current ||
          isRecording ||
          currentHouseholdRef.current !== householdId
        ) {
          URL.revokeObjectURL(objectUrl)
          return
        }
        const nowMs = Date.now()
        const expiresAtMs = nowMs + replayWindowMs
        const sizeBytes = wavBlob.size

        // Calculate approximate duration from 24kHz 16-bit mono PCM (48,000 bytes/sec + 44 byte header)
        const audioDurationSec = sizeBytes > 44 ? (sizeBytes - 44) / 48000 : 0

        bufferRef.current = {
          speech,
          responseId: targetId,
          audioUrl: objectUrl,
          audioSizeBytes: sizeBytes,
          durationSeconds: audioDurationSec,
          expiresAtMs,
        }

        setReplayInfo({
          responseId: targetId,
          audioSizeBytes: sizeBytes,
          expiresAtMs,
          isExpired: false,
          durationSeconds: audioDurationSec,
        })

        // Schedule bounded replay eviction timer
        expiryTimerRef.current = setTimeout(handleExpiryTimeout, replayWindowMs)

        if (audioRef.current) {
          audioRef.current.src = objectUrl
          audioRef.current.currentTime = 0
          setState('playing')
          try {
            await audioRef.current.play()
          } catch {
            setState('stopped')
            setError('Browser blocked audio playback. Click Play to listen.')
          }
        }
      } catch (err: unknown) {
        if (abortCtrl.signal.aborted) {
          setState((prev) => (prev === 'generating' ? 'stopped' : prev))
          return
        }

        // Fall back to browser Web Speech synthesis when Kokoro TTS is unavailable
        const canFallbackToBrowserTts =
          typeof window !== 'undefined' &&
          'speechSynthesis' in window &&
          typeof SpeechSynthesisUtterance !== 'undefined' &&
          !isMutedRef.current &&
          !isRecording &&
          currentHouseholdRef.current === householdId &&
          speech.text.trim().length > 0 &&
          (!(err instanceof ApiError) ||
            err.status === 0 ||
            err.status === 502 ||
            err.status === 503 ||
            err.status === 504)

        if (canFallbackToBrowserTts) {
          try {
            cancelBrowserSpeech()
            const utterance = new SpeechSynthesisUtterance(speech.text)
            utterance.rate =
              typeof speech.speed === 'number' && Number.isFinite(speech.speed)
                ? Math.max(0.5, Math.min(2, speech.speed))
                : 1
            utteranceRef.current = utterance
            utterance.onstart = () => {
              if (utteranceRef.current === utterance) {
                setState('playing')
              }
            }
            utterance.onend = () => {
              if (utteranceRef.current === utterance) {
                utteranceRef.current = null
                setState('stopped')
              }
            }
            utterance.onerror = () => {
              if (utteranceRef.current === utterance) {
                utteranceRef.current = null
                setState('stopped')
              }
            }
            setState('playing')
            window.speechSynthesis.speak(utterance)
            return
          } catch {
            // Fall through to standard error state if browser TTS fails
          }
        }

        let userMessage = 'Failed to generate speech audio.'
        if (err instanceof ApiError) {
          if (err.status === 503) {
            userMessage = 'Speech service is unavailable or busy. Please check Kokoro service.'
          } else if (err.status === 504) {
            userMessage = 'Speech synthesis timed out.'
          } else if (err.status === 400 || err.status === 422) {
            userMessage = 'Speech parameters were invalid.'
          } else if (err.status === 502) {
            userMessage = 'Speech service returned invalid audio format.'
          } else if (err.message) {
            userMessage = err.message
          }
        } else if (err instanceof Error) {
          userMessage = err.message
        }
        setError(userMessage)
        setState('error')
      } finally {
        if (activeAbortCtrl.current === abortCtrl) {
          activeAbortCtrl.current = null
        }
      }
    },
    [householdId, isRecording, replayWindowMs, releaseBuffer, handleExpiryTimeout, cancelBrowserSpeech]
  )

  // Explicit Replay helper
  const replay = useCallback(async () => {
    if (!bufferRef.current) return
    await play(bufferRef.current.speech, bufferRef.current.responseId)
  }, [play])

  const effectiveState: SpeechPlaybackState =
    isRecording && (state === 'playing' || state === 'generating') ? 'stopped' : state

  return {
    state: effectiveState,
    isMuted,
    activeSpeechId,
    error,
    replayInfo,
    isReplayAvailable,
    play,
    stop,
    replay,
    toggleMute,
    clearError,
  }
}
