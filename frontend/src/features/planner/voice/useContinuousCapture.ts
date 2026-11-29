/**
 * Continuous microphone capture and automatic utterance finalization hook (Phase 6B.1 / repaired).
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
  encodeMonoWav16BitBlob,
  estimatePitchNormalized,
  PreRollRingBuffer,
} from './pcmWavEncoder'
import {
  createInitialEndpointingState,
  DEFAULT_ENDPOINTING_CONFIG,
  stepEndpointing,
  type EndpointingConfig,
  type EndpointingState,
  type FinalizationReason,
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

export interface CaptureDiagnostics {
  trackState: string
  audioContextState: string
  inputLevel: number
  threshold: number
  speechDetected: boolean
  trailingSilenceMs: number
  finalizationReason: FinalizationReason
  lastBlobSize: number | null
  lastBlobMime: string | null
}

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
  audioPitch: number
  error: string | null
  supportedFormat: SupportedAudioFormat | null
  diagnostics: CaptureDiagnostics
  startListening: () => Promise<boolean>
  suspendCapture: (reason?: string) => void
  resumeListening: () => void
  endListening: () => void
  clearError: () => void
}

const DEFAULT_MAX_BYTES = 9 * 1024 * 1024 // 9 MB client ceiling
const PRE_ROLL_SECONDS = 0.4 // 400ms bounded pre-roll
const BARGE_IN_RMS_THRESHOLD = 0.045
const BARGE_IN_HOLD_MS = 65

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
  const [audioPitch, setAudioPitch] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [diagnostics, setDiagnostics] = useState<CaptureDiagnostics>({
    trackState: 'none',
    audioContextState: 'none',
    inputLevel: 0,
    threshold: endpointingConfig.speechStartRmsThreshold,
    speechDetected: false,
    trailingSilenceMs: 0,
    finalizationReason: null,
    lastBlobSize: null,
    lastBlobMime: null,
  })

  const supportedFormat = getSupportedAudioFormat()

  const generationRef = useRef(0)
  const stateRef = useRef<ContinuousCaptureState>('idle')
  const sessionIdRef = useRef(sessionId)
  const streamRef = useRef<MediaStream | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const processorRef = useRef<ScriptProcessorNode | null>(null)
  const gainRef = useRef<GainNode | null>(null)
  const rafRef = useRef<number | null>(null)
  const preRollRef = useRef<PreRollRingBuffer | null>(null)
  const pcmChunksRef = useRef<Float32Array[]>([])
  const pcmBytesRef = useRef(0)
  const endpointStateRef = useRef<EndpointingState>(createInitialEndpointingState())
  const bargeInStartMsRef = useRef<number | null>(null)
  const abortCtrlRef = useRef<AbortController | null>(null)
  const mountedRef = useRef(true)

  const allowBargeInRef = useRef(allowBargeInWhileSuspended)
  const onBargeInRef = useRef(onBargeInDetected)
  const onTranscriptRef = useRef(onFinalizedTranscript)

  useEffect(() => {
    allowBargeInRef.current = allowBargeInWhileSuspended
    onBargeInRef.current = onBargeInDetected
    onTranscriptRef.current = onFinalizedTranscript
  }, [allowBargeInWhileSuspended, onBargeInDetected, onFinalizedTranscript])

  const setCaptureState = useCallback((next: ContinuousCaptureState) => {
    stateRef.current = next
    if (mountedRef.current) {
      setState(next)
    }
  }, [])

  const clearUtteranceBuffers = useCallback(() => {
    pcmChunksRef.current = []
    pcmBytesRef.current = 0
    preRollRef.current?.clear()
  }, [])

  const stopActiveRecorder = useCallback(
    (discard: boolean) => {
      if (discard) {
        clearUtteranceBuffers()
      }
    },
    [clearUtteranceBuffers]
  )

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
      clearUtteranceBuffers()
      if (processorRef.current) {
        processorRef.current.onaudioprocess = null
        try {
          processorRef.current.disconnect()
        } catch {
          // ignore
        }
        processorRef.current = null
      }
      if (gainRef.current) {
        try {
          gainRef.current.disconnect()
        } catch {
          // ignore
        }
        gainRef.current = null
      }
      if (audioCtxRef.current) {
        audioCtxRef.current.close().catch(() => {})
        audioCtxRef.current = null
      }
      analyserRef.current = null
      preRollRef.current = null
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => {
          t.onended = null
          try {
            t.stop()
          } catch {
            // ignore
          }
        })
        streamRef.current = null
      }
      endpointStateRef.current = createInitialEndpointingState()
      bargeInStartMsRef.current = null
      if (mountedRef.current) {
        setAudioLevel(0)
        setDiagnostics((d) => ({
          ...d,
          trackState: 'none',
          audioContextState: 'none',
          inputLevel: 0,
          speechDetected: false,
          trailingSilenceMs: 0,
        }))
      }
      setCaptureState(nextState)
    },
    [clearUtteranceBuffers, setCaptureState]
  )

  useEffect(() => {
    const prev = sessionIdRef.current
    sessionIdRef.current = sessionId
    // Reset only when switching between two active backend sessions, not on initial 'inactive' -> UUID transition.
    if (prev !== 'inactive' && sessionId !== 'inactive' && prev !== sessionId) {
      cleanupAll('ended')
    }
  }, [sessionId, cleanupAll])

  // End listening on household change or unmount only
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      cleanupAll('ended')
    }
  }, [householdId, cleanupAll])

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
          onTranscriptRef.current?.({
            utteranceId,
            sessionId: sessionIdRef.current,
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
    [householdId, setCaptureState]
  )

  const beginUtteranceRecording = useCallback(
    (gen: number) => {
      if (generationRef.current !== gen) return
      const preRoll = preRollRef.current?.drain()
      pcmChunksRef.current = preRoll && preRoll.length > 0 ? [preRoll] : []
      pcmBytesRef.current = preRoll ? preRoll.length * 2 : 0
      setCaptureState('capturing')
    },
    [setCaptureState]
  )

  const finalizeCurrentUtterance = useCallback(
    (gen: number) => {
      if (generationRef.current !== gen) return
      const ctx = audioCtxRef.current
      const sampleRate = ctx?.sampleRate ?? 48000
      const chunks = pcmChunksRef.current
      clearUtteranceBuffers()
      if (chunks.length === 0) {
        setCaptureState('listening')
        return
      }
      const blob = encodeMonoWav16BitBlob(chunks, sampleRate)
      if (mountedRef.current) {
        setDiagnostics((d) => ({
          ...d,
          lastBlobSize: blob.size,
          lastBlobMime: 'audio/wav',
        }))
      }
      void submitUtterance(blob, { mimeType: 'audio/wav', extension: 'wav' }, gen)
    },
    [clearUtteranceBuffers, setCaptureState, submitUtterance]
  )

  const startAnalysisLoop = useCallback(
    (gen: number) => {
      const analyser = analyserRef.current
      if (!analyser) return
      const data = new Float32Array(analyser.fftSize)
      let lastDiagUpdateMs = 0

      const tick = () => {
        if (generationRef.current !== gen || !mountedRef.current) return
        const curState = stateRef.current
        const nowMs = performance.now()

        if (curState === 'listening' || curState === 'capturing') {
          analyser.getFloatTimeDomainData(data)
          let sumSq = 0
          for (let i = 0; i < data.length; i++) {
            sumSq += data[i] * data[i]
          }
          const rms = Math.sqrt(sumSq / data.length)
          const perceptualLevel = Math.min(
            1,
            Math.pow(Math.max(0, rms - 0.004) * 12, 0.65)
          )
          setAudioLevel(perceptualLevel)
          const pitchNorm = estimatePitchNormalized(
            data,
            audioCtxRef.current?.sampleRate ?? 48000,
            rms
          )
          if (pitchNorm !== null) {
            setAudioPitch((prev) => prev * 0.65 + pitchNorm * 0.35)
          } else {
            setAudioPitch((prev) => (prev < 0.02 ? 0 : prev * 0.8))
          }

          const { nextState, action } = stepEndpointing(
            endpointStateRef.current,
            rms,
            nowMs,
            endpointingConfig
          )
          endpointStateRef.current = nextState

          if (nowMs - lastDiagUpdateMs >= 150) {
            lastDiagUpdateMs = nowMs
            const track = streamRef.current?.getAudioTracks()[0]
            setDiagnostics((d) => ({
              ...d,
              trackState: track ? `${track.readyState}${track.muted ? ' (muted)' : ''}` : 'none',
              audioContextState: audioCtxRef.current?.state ?? 'none',
              inputLevel: Number(rms.toFixed(4)),
              threshold: Number(
                Math.max(
                  endpointingConfig.speechStartRmsThreshold,
                  nextState.noiseFloorRms * 2.2
                ).toFixed(4)
              ),
              speechDetected: nextState.isCapturing,
              trailingSilenceMs: Math.round(nextState.trailingSilenceMs),
              finalizationReason:
                nextState.finalizationReason ?? d.finalizationReason,
            }))
          }

          if (action === 'start_capture' && curState === 'listening') {
            beginUtteranceRecording(gen)
          } else if (action === 'finalize_utterance' && curState === 'capturing') {
            finalizeCurrentUtterance(gen)
          } else if (action === 'discard_silence' && curState === 'capturing') {
            clearUtteranceBuffers()
            setCaptureState('listening')
          }
        } else if (curState === 'suspended' && allowBargeInRef.current) {
          analyser.getFloatTimeDomainData(data)
          let sumSq = 0
          for (let i = 0; i < data.length; i++) {
            sumSq += data[i] * data[i]
          }
          const rms = Math.sqrt(sumSq / data.length)
          if (rms >= BARGE_IN_RMS_THRESHOLD) {
            const startMs = bargeInStartMsRef.current ?? nowMs
            bargeInStartMsRef.current = startMs
            if (nowMs - startMs >= BARGE_IN_HOLD_MS) {
              bargeInStartMsRef.current = null
              onBargeInRef.current?.()
              endpointStateRef.current = {
                phase: 'speech_active',
                isCapturing: true,
                onsetCandidateMs: null,
                speechStartMs: nowMs,
                lastSpeechMs: nowMs,
                trailingSilenceMs: 0,
                finalizedForCurrentUtterance: false,
                finalizationReason: null,
                noiseFloorRms: 0.005,
              }
              beginUtteranceRecording(gen)
            }
          } else {
            bargeInStartMsRef.current = null
          }
        } else {
          bargeInStartMsRef.current = null
          setAudioLevel(0)
        }
        rafRef.current = requestAnimationFrame(tick)
      }

      rafRef.current = requestAnimationFrame(tick)
    },
    [
      beginUtteranceRecording,
      clearUtteranceBuffers,
      endpointingConfig,
      finalizeCurrentUtterance,
      setCaptureState,
    ]
  )

  const startListening = useCallback(async (): Promise<boolean> => {
    if (!supportedFormat) {
      setError('Browser audio recording is not supported.')
      setCaptureState('error')
      return false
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
        return false
      }

      const audioTracks = stream.getAudioTracks()
      if (audioTracks.length === 0 || audioTracks[0].readyState !== 'live') {
        stream.getTracks().forEach((t) => t.stop())
        setError('No live microphone track available.')
        setCaptureState('error')
        return false
      }

      audioTracks[0].onended = () => {
        if (generationRef.current === gen && mountedRef.current) {
          cleanupAll('error')
          setError('Microphone disconnected or permission revoked.')
        }
      }

      streamRef.current = stream
      const ctx = new AudioContext()
      if (ctx.state === 'suspended') {
        await ctx.resume()
      }
      audioCtxRef.current = ctx
      const source = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 1024
      source.connect(analyser)
      analyserRef.current = analyser

      preRollRef.current = new PreRollRingBuffer(
        Math.round(ctx.sampleRate * PRE_ROLL_SECONDS)
      )
      const processor = ctx.createScriptProcessor(2048, 1, 1)
      const silentGain = ctx.createGain()
      silentGain.gain.value = 0

      processor.onaudioprocess = (ev: AudioProcessingEvent) => {
        if (generationRef.current !== gen || !mountedRef.current) return
        const input = ev.inputBuffer.getChannelData(0)
        const cur = stateRef.current
        if (cur === 'listening' || (cur === 'suspended' && allowBargeInRef.current)) {
          preRollRef.current?.push(input)
        } else if (cur === 'capturing') {
          const byteLen = input.length * 2
          if (pcmBytesRef.current + byteLen + 44 <= maxBytes) {
            pcmChunksRef.current.push(new Float32Array(input))
            pcmBytesRef.current += byteLen
          }
        }
      }

      source.connect(processor)
      processor.connect(silentGain)
      silentGain.connect(ctx.destination)
      processorRef.current = processor
      gainRef.current = silentGain

      endpointStateRef.current = createInitialEndpointingState()
      setCaptureState('listening')
      startAnalysisLoop(gen)
      return true
    } catch (err) {
      if (generationRef.current !== gen || !mountedRef.current) return false
      const msg = err instanceof Error ? err.message : 'Microphone permission denied.'
      setError(msg)
      setCaptureState('error')
      return false
    }
  }, [cleanupAll, maxBytes, setCaptureState, startAnalysisLoop, supportedFormat])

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
    audioPitch,
    error,
    supportedFormat,
    diagnostics,
    startListening,
    suspendCapture,
    resumeListening,
    endListening,
    clearError,
  }
}
