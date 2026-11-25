/**
 * Continuous microphone capture and automatic utterance finalization hook (Phase 6B.1).
 *
 * - User gesture starts listening once.
 * - Detects speech onset and trailing-silence endpointing via Web Audio RMS energy.
 * - Creates an independently decodable MediaRecorder payload per utterance.
 * - Submits finalized audio through the existing authenticated `transcribeAudio` API.
 * - Suspends capture during transcription and exposes suspend/resume for playback.
 * - Guards against stale callbacks across household/session changes or unmount.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import {
  transcribeAudio,
  type TranscriptionOutcome,
} from '../../../api/assistant'
import { getSupportedAudioFormat, type SupportedAudioFormat } from './audioFormats'
import {
  createInitialEndpointingState,
  DEFAULT_ENDPOINTING_CONFIG,
  stepEndpointing,
  type EndpointingConfig,
  type EndpointingState,
} from './utteranceEndpointing'

export type ContinuousCaptureState =
  | 'idle'
  | 'requesting_permission'
  | 'listening'
  | 'capturing'
  | 'transcribing'
  | 'suspended'
  | 'error'
  | 'ended'

export interface FinalizedTranscriptEvent {
  utteranceId: string
  sessionId: string
  householdId: string
  text: string
  outcome: TranscriptionOutcome
  capturedAt: string
}

export interface UseContinuousCaptureOptions {
  householdId: string
  sessionId: string
  endpointingConfig?: EndpointingConfig
  maxBytes?: number
  allowBargeInWhileSuspended?: boolean
  onBargeInDetected?: () => void
  onFinalizedTranscript?: (event: FinalizedTranscriptEvent) => void
}

export interface UseContinuousCaptureReturn {
  state: ContinuousCaptureState
  audioLevel: number
  error: string | null
  supportedFormat: SupportedAudioFormat | null
  startListening: () => Promise<void>
  suspendCapture: (reason?: string) => void
  resumeListening: () => void
  endListening: () => void
  clearError: () => void
}

const DEFAULT_MAX_BYTES = 9 * 1024 * 1024 // 9 MB client ceiling
const BARGE_IN_RMS_THRESHOLD = 0.045
const BARGE_IN_SUSTAINED_FRAMES = 4

export function useContinuousCapture({
  householdId,
  sessionId,
  endpointingConfig = DEFAULT_ENDPOINTING_CONFIG,
  maxBytes = DEFAULT_MAX_BYTES,
  allowBargeInWhileSuspended = false,
  onBargeInDetected,
  onFinalizedTranscript,
}: UseContinuousCaptureOptions): UseContinuousCaptureReturn {
  const [state, setState] = useState<ContinuousCaptureState>('idle')
  const [audioLevel, setAudioLevel] = useState(0)
  const [error, setError] = useState<string | null>(null)

  const supportedFormat = getSupportedAudioFormat()

  const generationRef = useRef(0)
  const stateRef = useRef<ContinuousCaptureState>('idle')
  const streamRef = useRef<MediaStream | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const rafRef = useRef<number | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const bytesRef = useRef(0)
  const endpointStateRef = useRef<EndpointingState>(createInitialEndpointingState())
  const bargeInFramesRef = useRef(0)
  const abortCtrlRef = useRef<AbortController | null>(null)
  const mountedRef = useRef(true)

  const setCaptureState = useCallback((next: ContinuousCaptureState) => {
    stateRef.current = next
    if (mountedRef.current) {
      setState(next)
    }
  }, [])

  const stopActiveRecorder = useCallback((discard: boolean) => {
    const rec = recorderRef.current
    recorderRef.current = null
    if (rec && rec.state !== 'inactive') {
      if (discard) {
        rec.ondataavailable = null
        rec.onstop = null
      }
      try {
        rec.stop()
      } catch {
        // ignore
      }
    }
    if (discard) {
      chunksRef.current = []
      bytesRef.current = 0
    }
  }, [])

  const cleanupAll = useCallback(
    (nextState: ContinuousCaptureState) => {
      generationRef.current += 1
      if (rafRef.current !== null) {
        cancelAnimationFrame(rafRef.current)
        rafRef.current = null
      }
      if (abortCtrlRef.current) {
        abortCtrlRef.current.abort()
        abortCtrlRef.current = null
      }
      stopActiveRecorder(true)
      if (audioCtxRef.current) {
        audioCtxRef.current.close().catch(() => {})
        audioCtxRef.current = null
      }
      analyserRef.current = null
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => {
          try {
            t.stop()
          } catch {
            // ignore
          }
        })
        streamRef.current = null
      }
      endpointStateRef.current = createInitialEndpointingState()
      if (mountedRef.current) {
        setAudioLevel(0)
      }
      setCaptureState(nextState)
    },
    [setCaptureState, stopActiveRecorder]
  )

  // End listening on household/session change or unmount
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      cleanupAll('ended')
    }
  }, [householdId, sessionId, cleanupAll])

  // Suspend capture conservatively when tab becomes hidden
  useEffect(() => {
    const handleVisibilityChange = () => {
      if (
        typeof document !== 'undefined' &&
        document.visibilityState === 'hidden' &&
        (stateRef.current === 'listening' || stateRef.current === 'capturing')
      ) {
        stopActiveRecorder(true)
        endpointStateRef.current = createInitialEndpointingState()
        setAudioLevel(0)
        setCaptureState('suspended')
      }
    }
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', handleVisibilityChange)
      return () => {
        document.removeEventListener('visibilitychange', handleVisibilityChange)
      }
    }
  }, [setCaptureState, stopActiveRecorder])

  const submitUtterance = useCallback(
    async (blob: Blob, format: SupportedAudioFormat, gen: number) => {
      if (generationRef.current !== gen || !mountedRef.current) return
      if (blob.size === 0) {
        setCaptureState('listening')
        return
      }

      setCaptureState('transcribing')
      const utteranceId =
        typeof crypto !== 'undefined' && crypto.randomUUID
          ? crypto.randomUUID()
          : `utt-${Date.now()}`

      const ctrl = new AbortController()
      abortCtrlRef.current = ctrl

      try {
        const result = await transcribeAudio(
          householdId,
          blob,
          `utterance.${format.extension}`,
          ctrl.signal
        )
        if (generationRef.current !== gen || !mountedRef.current) return

        if (result.outcome === 'success' && result.text.trim()) {
          onFinalizedTranscript?.({
            utteranceId,
            sessionId,
            householdId,
            text: result.text.trim(),
            outcome: result.outcome,
            capturedAt: new Date().toISOString(),
          })
        }
        // Resume listening automatically after completion (including no_speech/empty)
        endpointStateRef.current = createInitialEndpointingState()
        setCaptureState('listening')
      } catch (err) {
        if (generationRef.current !== gen || !mountedRef.current) return
        if (err instanceof DOMException && err.name === 'AbortError') {
          return
        }
        const msg = err instanceof Error ? err.message : 'Transcription failed.'
        setError(msg)
        setCaptureState('error')
      } finally {
        if (abortCtrlRef.current === ctrl) {
          abortCtrlRef.current = null
        }
      }
    },
    [householdId, sessionId, onFinalizedTranscript, setCaptureState]
  )

  const beginUtteranceRecording = useCallback(
    (gen: number) => {
      const stream = streamRef.current
      const format = supportedFormat
      if (!stream || !format || generationRef.current !== gen) return

      chunksRef.current = []
      bytesRef.current = 0

      const options: MediaRecorderOptions = format.mimeType
        ? { mimeType: format.mimeType }
        : {}
      const rec = new MediaRecorder(stream, options)
      recorderRef.current = rec

      rec.ondataavailable = (ev: BlobEvent) => {
        if (generationRef.current !== gen) return
        if (ev.data && ev.data.size > 0) {
          if (bytesRef.current + ev.data.size <= maxBytes) {
            chunksRef.current.push(ev.data)
            bytesRef.current += ev.data.size
          }
        }
      }

      rec.onstop = () => {
        if (generationRef.current !== gen) return
        const recorded = chunksRef.current
        chunksRef.current = []
        bytesRef.current = 0
        const blob = new Blob(recorded, { type: format.mimeType || 'audio/webm' })
        void submitUtterance(blob, format, gen)
      }

      rec.start(250)
      setCaptureState('capturing')
    },
    [maxBytes, setCaptureState, submitUtterance, supportedFormat]
  )

  const startAnalysisLoop = useCallback(
    (gen: number) => {
      const analyser = analyserRef.current
      if (!analyser) return
      const data = new Float32Array(analyser.fftSize)

      const tick = () => {
        if (generationRef.current !== gen || !mountedRef.current) return
        const curState = stateRef.current
        if (curState === 'listening' || curState === 'capturing') {
          analyser.getFloatTimeDomainData(data)
          let sumSq = 0
          for (let i = 0; i < data.length; i++) {
            sumSq += data[i] * data[i]
          }
          const rms = Math.sqrt(sumSq / data.length)
          setAudioLevel(Math.min(1, rms * 8))

          const { nextState, action } = stepEndpointing(
            endpointStateRef.current,
            rms,
            performance.now(),
            endpointingConfig
          )
          endpointStateRef.current = nextState

          if (action === 'start_capture' && curState === 'listening') {
            beginUtteranceRecording(gen)
          } else if (action === 'finalize_utterance' && curState === 'capturing') {
            stopActiveRecorder(false)
          } else if (action === 'discard_silence' && curState === 'capturing') {
            stopActiveRecorder(true)
            setCaptureState('listening')
          }
        } else if (curState === 'suspended' && allowBargeInWhileSuspended) {
          analyser.getFloatTimeDomainData(data)
          let sumSq = 0
          for (let i = 0; i < data.length; i++) {
            sumSq += data[i] * data[i]
          }
          const rms = Math.sqrt(sumSq / data.length)
          if (rms >= BARGE_IN_RMS_THRESHOLD) {
            bargeInFramesRef.current += 1
            if (bargeInFramesRef.current >= BARGE_IN_SUSTAINED_FRAMES) {
              bargeInFramesRef.current = 0
              onBargeInDetected?.()
              endpointStateRef.current = {
                isCapturing: true,
                speechStartMs: performance.now(),
                lastSpeechMs: performance.now(),
                finalizedForCurrentUtterance: false,
                noiseFloorRms: 0.005,
              }
              beginUtteranceRecording(gen)
            }
          } else {
            bargeInFramesRef.current = 0
          }
        } else {
          bargeInFramesRef.current = 0
          setAudioLevel(0)
        }
        rafRef.current = requestAnimationFrame(tick)
      }

      rafRef.current = requestAnimationFrame(tick)
    },
    [beginUtteranceRecording, endpointingConfig, setCaptureState, stopActiveRecorder]
  )

  const startListening = useCallback(async () => {
    if (!supportedFormat) {
      setError('Browser audio recording is not supported.')
      setCaptureState('error')
      return
    }
    cleanupAll('requesting_permission')
    const gen = generationRef.current
    setError(null)

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      })
      if (generationRef.current !== gen || !mountedRef.current) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }

      streamRef.current = stream
      const ctx = new AudioContext()
      audioCtxRef.current = ctx
      const source = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 1024
      source.connect(analyser)
      analyserRef.current = analyser

      endpointStateRef.current = createInitialEndpointingState()
      setCaptureState('listening')
      startAnalysisLoop(gen)
    } catch (err) {
      if (generationRef.current !== gen || !mountedRef.current) return
      const msg = err instanceof Error ? err.message : 'Microphone permission denied.'
      setError(msg)
      setCaptureState('error')
    }
  }, [cleanupAll, setCaptureState, startAnalysisLoop, supportedFormat])

  const suspendCapture = useCallback(() => {
    const cur = stateRef.current
    if (cur === 'listening' || cur === 'capturing') {
      stopActiveRecorder(true)
      endpointStateRef.current = createInitialEndpointingState()
      setAudioLevel(0)
      setCaptureState('suspended')
    }
  }, [setCaptureState, stopActiveRecorder])

  const resumeListening = useCallback(() => {
    if (stateRef.current === 'suspended' && streamRef.current) {
      endpointStateRef.current = createInitialEndpointingState()
      setCaptureState('listening')
    }
  }, [setCaptureState])

  const endListening = useCallback(() => {
    cleanupAll('ended')
  }, [cleanupAll])

  const clearError = useCallback(() => {
    setError(null)
  }, [])

  return {
    state,
    audioLevel,
    error,
    supportedFormat,
    startListening,
    suspendCapture,
    resumeListening,
    endListening,
    clearError,
  }
}
