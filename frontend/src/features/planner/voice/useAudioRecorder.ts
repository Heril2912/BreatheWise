/**
 * Custom React hook managing audio capture lifecycle, bounded buffering, and cleanup (Phase 4A.3).
 *
 * Guarantees:
 * - Requests microphone only (no video).
 * - Enforces max duration (120s) and max byte safeguards (9 MB client ceiling).
 * - Bounded slice chunking (250ms chunks) preventing unbounded memory growth.
 * - Auto-stops MediaStream tracks on error, cancellation, teardown, or unmount.
 * - Distinguishes Stop & Transcribe from Cancel.
 * - Protects against async late dataavailable/stop events after cancellation.
 */

import { useState, useRef, useEffect, useCallback } from 'react'
import { getSupportedAudioFormat, type SupportedAudioFormat } from './audioFormats'

export type RecorderState =
  | 'idle'
  | 'requesting_permission'
  | 'recording'
  | 'stopped'
  | 'error'

export interface AudioRecordingLimits {
  maxDurationSeconds: number
  maxBytes: number
}

export const DEFAULT_RECORDING_LIMITS: AudioRecordingLimits = {
  maxDurationSeconds: 120, // 2 minutes matching backend limit
  maxBytes: 9 * 1024 * 1024, // 9 MB safe client ceiling (backend allows 10 MB)
}

export interface UseAudioRecorderReturn {
  state: RecorderState
  elapsedSeconds: number
  error: string | null
  supportedFormat: SupportedAudioFormat | null
  startRecording: () => Promise<void>
  stopAndFinalize: () => void
  cancelRecording: () => void
  clearError: () => void
  recordedBlob: Blob | null
  recordedFormat: SupportedAudioFormat | null
}

export function useAudioRecorder(
  limits: AudioRecordingLimits = DEFAULT_RECORDING_LIMITS,
  onRecordingComplete?: (blob: Blob, format: SupportedAudioFormat) => void
): UseAudioRecorderReturn {
  const [state, setState] = useState<RecorderState>('idle')
  const [elapsedSeconds, setElapsedSeconds] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null)
  const [recordedFormat, setRecordedFormat] = useState<SupportedAudioFormat | null>(null)

  const mediaStreamRef = useRef<MediaStream | null>(null)
  const mediaRecorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const accumulatedBytesRef = useRef<number>(0)
  const timerIdRef = useRef<number | null>(null)
  const isCancelledRef = useRef<boolean>(false)
  const activeFormatRef = useRef<SupportedAudioFormat | null>(null)
  const mountedRef = useRef<boolean>(true)

  // Track component mounted state
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  // Safely stop all active MediaStream tracks
  const stopMediaStream = useCallback(() => {
    if (mediaStreamRef.current) {
      try {
        mediaStreamRef.current.getTracks().forEach((track) => {
          track.stop()
        })
      } catch {
        // Ignore errors during track cleanup
      }
      mediaStreamRef.current = null
    }
  }, [])

  // Clear interval timer
  const clearTimer = useCallback(() => {
    if (timerIdRef.current) {
      clearInterval(timerIdRef.current)
      timerIdRef.current = null
    }
  }, [])

  // Teardown recorder resources completely
  const cleanup = useCallback(() => {
    clearTimer()
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop()
      } catch {
        // Ignore stop error
      }
    }
    mediaRecorderRef.current = null
    stopMediaStream()
    chunksRef.current = []
    accumulatedBytesRef.current = 0
  }, [clearTimer, stopMediaStream])

  // Stop & Finalize recording
  const stopAndFinalize = useCallback(() => {
    if (state !== 'recording') return
    isCancelledRef.current = false
    clearTimer()
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop()
      } catch (err) {
        if (mountedRef.current) {
          setError(err instanceof Error ? err.message : 'Error stopping recording.')
          setState('error')
        }
      }
    }
  }, [state, clearTimer])

  // Cancel recording and discard data
  const cancelRecording = useCallback(() => {
    isCancelledRef.current = true
    cleanup()
    if (mountedRef.current) {
      setElapsedSeconds(0)
      setState('idle')
    }
  }, [cleanup])

  // Start recording
  const startRecording = useCallback(async () => {
    if (typeof window === 'undefined' || !navigator?.mediaDevices?.getUserMedia) {
      setError('Audio recording is not supported in this browser or context.')
      setState('error')
      return
    }

    const fmt = getSupportedAudioFormat()
    if (!fmt) {
      setError('No compatible audio container format supported by both your browser and the server.')
      setState('error')
      return
    }

    // Reset previous recording data
    cleanup()
    isCancelledRef.current = false
    activeFormatRef.current = fmt
    setRecordedBlob(null)
    setRecordedFormat(null)
    setError(null)
    setElapsedSeconds(0)
    setState('requesting_permission')

    let stream: MediaStream | null = null
    try {
      // Audio-only with standard noise suppression preferences
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      })
    } catch (err: unknown) {
      if (!mountedRef.current || isCancelledRef.current) {
        if (stream) {
          stream.getTracks().forEach((t) => t.stop())
        }
        return
      }

      let msg = 'Failed to access microphone.'
      if (err instanceof DOMException) {
        if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
          msg = 'Microphone permission denied. Please allow microphone access in your browser settings.'
        } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
          msg = 'No microphone device found on your system.'
        } else if (err.name === 'NotReadableError' || err.name === 'TrackStartError') {
          msg = 'Microphone is already in use by another application.'
        }
      }
      setError(msg)
      setState('error')
      return
    }

    // Handle cancellation or unmount that occurred while awaiting permission
    if (!mountedRef.current || isCancelledRef.current) {
      stream.getTracks().forEach((t) => t.stop())
      return
    }

    mediaStreamRef.current = stream

    // Listen to track ended event (e.g., unplugged or device revoked)
    stream.getAudioTracks().forEach((track) => {
      track.addEventListener('ended', () => {
        if (mountedRef.current && !isCancelledRef.current) {
          setError('Microphone disconnected or access revoked.')
          cancelRecording()
          setState('error')
        }
      })
    })

    // Instantiate MediaRecorder
    let recorder: MediaRecorder
    try {
      const options: MediaRecorderOptions = fmt.mimeType ? { mimeType: fmt.mimeType } : {}
      recorder = new MediaRecorder(stream, options)
    } catch (err) {
      stopMediaStream()
      if (mountedRef.current) {
        setError(`Failed to initialize recorder: ${err instanceof Error ? err.message : String(err)}`)
        setState('error')
      }
      return
    }

    mediaRecorderRef.current = recorder

    recorder.ondataavailable = (event: BlobEvent) => {
      if (isCancelledRef.current || !event.data || event.data.size === 0) {
        return
      }

      accumulatedBytesRef.current += event.data.size
      if (accumulatedBytesRef.current > limits.maxBytes) {
        // Enforce client-side byte limit safeguard
        cleanup()
        if (mountedRef.current) {
          setError(`Recording exceeded maximum allowed size of ${Math.round(limits.maxBytes / (1024 * 1024))} MB. Discarded.`)
          setState('error')
        }
        return
      }

      chunksRef.current.push(event.data)
    }

    recorder.onerror = () => {
      if (isCancelledRef.current) return
      cleanup()
      if (mountedRef.current) {
        setError('Media recording error occurred.')
        setState('error')
      }
    }

    recorder.onstop = () => {
      stopMediaStream()
      clearTimer()

      if (isCancelledRef.current || !mountedRef.current) {
        chunksRef.current = []
        return
      }

      const format = activeFormatRef.current || fmt
      const finalMime = format.mimeType || 'audio/webm'
      const blob = new Blob(chunksRef.current, { type: finalMime })
      chunksRef.current = []

      if (blob.size === 0) {
        setError('Recording was empty. Please check your microphone input.')
        setState('error')
        return
      }

      setRecordedBlob(blob)
      setRecordedFormat(format)
      setState('stopped')

      if (onRecordingComplete) {
        onRecordingComplete(blob, format)
      }
    }

    // Start recording with 250ms slice interval for bounded memory buffering
    try {
      recorder.start(250)
    } catch (err) {
      stopMediaStream()
      if (mountedRef.current) {
        setError(`Failed to start recording: ${err instanceof Error ? err.message : String(err)}`)
        setState('error')
      }
      return
    }

    setState('recording')

    // Start elapsed duration timer
    let ticks = 0
    timerIdRef.current = setInterval(() => {
      ticks += 1
      if (!mountedRef.current) return

      setElapsedSeconds(ticks)

      // Auto-stop at max duration limit
      if (ticks >= limits.maxDurationSeconds) {
        stopAndFinalize()
      }
    }, 1000)
  }, [
    cleanup,
    clearTimer,
    limits.maxBytes,
    limits.maxDurationSeconds,
    onRecordingComplete,
    stopAndFinalize,
    stopMediaStream,
    cancelRecording,
  ])

  // Cleanup on hook unmount
  useEffect(() => {
    return () => {
      isCancelledRef.current = true
      cleanup()
    }
  }, [cleanup])

  const clearError = useCallback(() => {
    setError(null)
    if (state === 'error') {
      setState('idle')
    }
  }, [state])

  return {
    state,
    elapsedSeconds,
    error,
    supportedFormat: getSupportedAudioFormat(),
    startRecording,
    stopAndFinalize,
    cancelRecording,
    clearError,
    recordedBlob,
    recordedFormat,
  }
}
