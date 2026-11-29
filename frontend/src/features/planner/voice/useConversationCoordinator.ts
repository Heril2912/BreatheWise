/**
 * Conversation Coordinator Hook (Phase 6B.2).
 *
 * Connects continuous microphone capture (6B.1) with backend conversation
 * sessions (6A.1) and finalized-turn execution (6A.2).
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import {
  endConversationSession,
  getConversationSession,
  startOrResumeConversationSession,
  submitFinalizedConversationTurn,
  updateConversationSessionPolicy,
  type AssistantInterpretationResponse,
  type ConversationSessionOut,
  type ConversationTurnResponse,
  type ConversationTurnResultKind,
  type ProposalApplyResponse,
} from '../../../api/assistant'
import {
  useContinuousCapture,
  type CaptureDiagnostics,
  type ContinuousCaptureState,
  type FinalizedTranscriptEvent,
} from './useContinuousCapture'
import {
  useSpeechPlayer,
  type SpeechPlaybackState,
} from './useSpeechPlayer'

export type CoordinatorState =
  | 'idle'
  | 'starting'
  | 'listening'
  | 'capturing'
  | 'transcribing'
  | 'processing'
  | 'updating_preference'
  | 'recovering'
  | 'paused'
  | 'error'
  | 'ended'

export interface ConversationMessageItem {
  id: string
  role: 'user' | 'assistant'
  text: string
  provenance?: 'voice' | 'typed'
  resultKind?: ConversationTurnResultKind
  workflowId?: string | null
  workflowRevision?: number | null
  proposalId?: string | null
  appliedActivityId?: string | null
  applyResult?: ProposalApplyResponse | null
  interpretationResult?: AssistantInterpretationResponse | null
  timestamp: string
}

/**
 * Immutable response handoff event for Phase 6C (automatic TTS + playback).
 */
export interface ConversationResponseEvent {
  responseId: string
  conversationId: string
  turnId: string
  resultKind: ConversationTurnResultKind
  displayText: string
  speakableText: string
  proposalId?: string | null
  appliedActivityId?: string | null
  isSessionValid: () => boolean
}

export interface PendingTurnRecovery {
  turnId: string
  text: string
  expectedRevision: number
}

export interface UseConversationCoordinatorOptions {
  householdId: string
  userId?: string
  householdTimezone?: string
  sttEnabled?: boolean
  ttsEnabled?: boolean
  onActivityApplied?: () => void | Promise<void>
  onResponseReady?: (event: ConversationResponseEvent) => void
}

export interface ActiveSpeechCaption {
  responseId: string
  text: string
  status: 'generating' | 'speaking' | 'stopped' | 'completed'
}

export interface UseConversationCoordinatorReturn {
  state: CoordinatorState
  session: ConversationSessionOut | null
  messages: ConversationMessageItem[]
  audioLevel: number
  audioPitch: number
  captureState: ContinuousCaptureState
  captureDiagnostics: CaptureDiagnostics
  error: string | null
  pendingRecovery: PendingTurnRecovery | null
  lastResponseEvent: ConversationResponseEvent | null
  speechState: SpeechPlaybackState
  isSpeakerMuted: boolean
  speechError: string | null
  activeCaption: ActiveSpeechCaption | null
  preferredAskBeforeSaving: boolean
  startConversation: () => Promise<void>
  endConversation: () => Promise<void>
  pauseMicrophone: () => void
  resumeMicrophone: () => void
  setAskBeforeSaving: (askBeforeSaving: boolean) => Promise<void>
  retryPendingTurn: () => Promise<void>
  reconcileSession: () => Promise<void>
  submitTypedTurn: (text: string) => Promise<boolean>
  toggleSpeakerMute: () => void
  stopSpeaking: () => void
  retrySpeechPlayback: () => Promise<void>
  acquireSuspension: (owner: string) => void
  releaseSuspension: (owner: string) => void
  clearError: () => void
}

const STOP_TALKING_RE =
  /^(stop talking|stop speaking|be quiet|quiet|shut up)\.?$/i
const END_CONVERSATION_RE =
  /^(end the conversation|end conversation|stop listening|goodbye|bye)\.?$/i
const BARE_STOP_RE = /^stop\.?$/i

function getConsentStorageKey(userId: string | undefined, householdId: string): string {
  return `bw_ask_before_saving:${userId || householdId || 'default'}`
}

function readStoredAskBeforeSaving(userId: string | undefined, householdId: string): boolean {
  try {
    const raw = window.localStorage.getItem(getConsentStorageKey(userId, householdId))
    if (raw === 'false') return false
    if (raw === 'true') return true
  } catch {
    // Ignore storage access errors in restricted contexts
  }
  return true
}

function writeStoredAskBeforeSaving(
  userId: string | undefined,
  householdId: string,
  val: boolean
): void {
  try {
    window.localStorage.setItem(getConsentStorageKey(userId, householdId), val ? 'true' : 'false')
  } catch {
    // Ignore storage access errors
  }
}

export function useConversationCoordinator({
  householdId,
  userId,
  householdTimezone,
  sttEnabled = true,
  ttsEnabled = true,
  onActivityApplied,
  onResponseReady,
}: UseConversationCoordinatorOptions): UseConversationCoordinatorReturn {
  const [coordState, setCoordState] = useState<CoordinatorState>('idle')
  const [session, setSession] = useState<ConversationSessionOut | null>(null)
  const [preferredAskBeforeSaving, setPreferredAskBeforeSaving] = useState<boolean>(() =>
    readStoredAskBeforeSaving(userId, householdId)
  )
  const [messages, setMessages] = useState<ConversationMessageItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [pendingRecovery, setPendingRecovery] =
    useState<PendingTurnRecovery | null>(null)
  const [lastResponseEvent, setLastResponseEvent] =
    useState<ConversationResponseEvent | null>(null)

  const generationRef = useRef(0)
  const sessionRef = useRef<ConversationSessionOut | null>(null)
  const inFlightTurnRef = useRef(false)
  const abortCtrlRef = useRef<AbortController | null>(null)
  const suspensionOwnersRef = useRef<Set<string>>(new Set())
  const [speechSuspended, setSpeechSuspended] = useState(false)
  const [manualSuspended, setManualSuspended] = useState(false)
  const deliveredResponseIdsRef = useRef<Set<string>>(new Set())
  const mountedRef = useRef(true)

  const addSuspensionOwner = useCallback((owner: string) => {
    suspensionOwnersRef.current.add(owner)
    if (owner === 'speech') setSpeechSuspended(true)
    if (owner === 'manual') setManualSuspended(true)
  }, [])

  const deleteSuspensionOwner = useCallback((owner: string) => {
    suspensionOwnersRef.current.delete(owner)
    if (owner === 'speech') setSpeechSuspended(false)
    if (owner === 'manual') setManualSuspended(false)
  }, [])

  const clearSuspensionOwners = useCallback(() => {
    suspensionOwnersRef.current.clear()
    setSpeechSuspended(false)
    setManualSuspended(false)
  }, [])

  const {
    state: speechPlayerState,
    isMuted: isSpeakerMuted,
    error: speechPlayerError,
    play: playSpeech,
    stop: stopSpeech,
    toggleMute: toggleSpeechMute,
    clearError: clearSpeechError,
  } = useSpeechPlayer({
    householdId,
    isRecording: false,
  })
  const playSpeechRef = useRef(playSpeech)
  const isSpeakerMutedRef = useRef(isSpeakerMuted)
  const endListeningRef = useRef<() => void>(() => {})

  useEffect(() => {
    playSpeechRef.current = playSpeech
    isSpeakerMutedRef.current = isSpeakerMuted
  }, [playSpeech, isSpeakerMuted])

  const updateSession = useCallback((next: ConversationSessionOut | null) => {
    sessionRef.current = next
    if (mountedRef.current) {
      setSession(next)
    }
  }, [])

  const endConversation = useCallback(async () => {
    generationRef.current += 1
    abortCtrlRef.current?.abort()
    endListeningRef.current()
    clearSuspensionOwners()
    setPendingRecovery(null)

    const activeSession = sessionRef.current
    updateSession(null)
    setCoordState('ended')
    stopSpeech()
    deliveredResponseIdsRef.current.clear()

    if (activeSession) {
      try {
        await endConversationSession(householdId, activeSession.conversation_id, {
          expected_revision: activeSession.revision,
        })
      } catch (err) {
        if (mountedRef.current) {
          setError(
            err instanceof Error
              ? `Microphone stopped, but ending backend session failed: ${err.message}`
              : 'Microphone stopped, but backend session close status is uncertain.'
          )
        }
      }
    }
  }, [clearSuspensionOwners, householdId, stopSpeech, updateSession])

  const executeTurn = useCallback(
    async (
      turnId: string,
      text: string,
      expectedRevision: number,
      gen: number
    ): Promise<boolean> => {
      const activeSession = sessionRef.current
      if (!activeSession || generationRef.current !== gen || inFlightTurnRef.current) {
        return false
      }

      inFlightTurnRef.current = true
      setCoordState('processing')
      setError(null)

      const ctrl = new AbortController()
      abortCtrlRef.current = ctrl

      try {
        const resp: ConversationTurnResponse = await submitFinalizedConversationTurn(
          householdId,
          activeSession.conversation_id,
          {
            text,
            turn_id: turnId,
            expected_revision: expectedRevision,
            timezone: householdTimezone,
          },
          ctrl.signal
        )

        if (generationRef.current !== gen || !mountedRef.current) return false

        updateSession({
          ...activeSession,
          revision: resp.revision,
          ask_before_saving: resp.ask_before_saving,
        })
        setPendingRecovery(null)

        setMessages((prev) => [
          ...prev,
          {
            id: `asst-${resp.turn_id}`,
            role: 'assistant',
            text: resp.display_text,
            resultKind: resp.result_kind,
            workflowId: resp.workflow_id,
            workflowRevision: resp.workflow_revision,
            proposalId: resp.proposal_id,
            appliedActivityId: resp.applied_activity_id,
            applyResult: resp.apply_result,
            interpretationResult: resp.interpretation_result,
            timestamp: new Date().toISOString(),
          },
        ])

        if (resp.result_kind === 'applied') {
          await onActivityApplied?.()
        }

        const responseEvent: ConversationResponseEvent = {
          responseId: `resp-${resp.turn_id}`,
          conversationId: resp.conversation_id,
          turnId: resp.turn_id,
          resultKind: resp.result_kind,
          displayText: resp.display_text,
          speakableText: resp.speakable_text,
          proposalId: resp.proposal_id,
          appliedActivityId: resp.applied_activity_id,
          isSessionValid: () =>
            generationRef.current === gen &&
            sessionRef.current?.conversation_id === resp.conversation_id,
        }
        setLastResponseEvent(responseEvent)
        onResponseReady?.(responseEvent)

        if (
          ttsEnabled &&
          !isSpeakerMutedRef.current &&
          responseEvent.speakableText.trim() &&
          !deliveredResponseIdsRef.current.has(responseEvent.responseId)
        ) {
          deliveredResponseIdsRef.current.add(responseEvent.responseId)
          // Acquire speech suspension before leaving processing so mic capture stays paused during playback.
          addSuspensionOwner('speech')
          setCoordState('paused')
          void playSpeechRef.current(
            {
              text: responseEvent.speakableText,
              voice: 'af_heart',
              speed: 1,
              response_kind: responseEvent.resultKind,
            },
            responseEvent.responseId
          )
        } else if (suspensionOwnersRef.current.size === 0) {
          setCoordState('listening')
        } else {
          setCoordState('paused')
        }
        return true
      } catch (err) {
        if (generationRef.current !== gen || !mountedRef.current) return false
        if (err instanceof DOMException && err.name === 'AbortError') return false

        const msg =
          err instanceof Error
            ? err.message
            : 'Turn submission failed; state may need reconciliation.'
        setError(msg)
        setPendingRecovery({ turnId, text, expectedRevision })
        setCoordState('recovering')
        return false
      } finally {
        inFlightTurnRef.current = false
        if (abortCtrlRef.current === ctrl) {
          abortCtrlRef.current = null
        }
      }
    },
    [
      addSuspensionOwner,
      householdId,
      householdTimezone,
      onActivityApplied,
      onResponseReady,
      ttsEnabled,
      updateSession,
    ]
  )

  const handleFinalizedTranscript = useCallback(
    (event: FinalizedTranscriptEvent) => {
      const activeSession = sessionRef.current
      if (!activeSession || event.sessionId !== activeSession.conversation_id) {
        return
      }
      if (inFlightTurnRef.current) {
        return
      }
      // Allow finalized voice commands while suspended only for TTS playback, not manual/UI pauses.
      if (
        suspensionOwnersRef.current.size > 0 &&
        !(
          suspensionOwnersRef.current.size === 1 &&
          suspensionOwnersRef.current.has('speech')
        )
      ) {
        return
      }

      const trimmed = event.text.trim()
      if (STOP_TALKING_RE.test(trimmed) || BARE_STOP_RE.test(trimmed)) {
        stopSpeech()
        deleteSuspensionOwner('speech')
        setCoordState('listening')
        return
      }
      if (END_CONVERSATION_RE.test(trimmed)) {
        void endConversation()
        return
      }

      const gen = generationRef.current
      setMessages((prev) => [
        ...prev,
        {
          id: `user-${event.utteranceId}`,
          role: 'user',
          text: event.text,
          provenance: 'voice',
          timestamp: event.capturedAt,
        },
      ])
      void executeTurn(event.utteranceId, event.text, activeSession.revision, gen)
    },
    [deleteSuspensionOwner, endConversation, executeTurn, stopSpeech]
  )

  const handleBargeInDetected = useCallback(() => {
    stopSpeech()
    deleteSuspensionOwner('speech')
    setCoordState('capturing')
  }, [deleteSuspensionOwner, stopSpeech])

  const capture = useContinuousCapture({
    householdId,
    sessionId: session?.conversation_id ?? 'inactive',
    allowBargeInWhileSuspended:
      speechPlayerState === 'playing' && speechSuspended && !manualSuspended,
    onBargeInDetected: handleBargeInDetected,
    onFinalizedTranscript: handleFinalizedTranscript,
  })
  const {
    state: captureState,
    audioLevel: captureAudioLevel,
    audioPitch: captureAudioPitch,
    diagnostics: captureDiagnostics,
    error: captureError,
    startListening: startCaptureListening,
    suspendCapture,
    resumeListening: resumeCaptureListening,
    endListening: endCaptureListening,
    clearError: clearCaptureError,
  } = capture

  useEffect(() => {
    endListeningRef.current = endCaptureListening
  }, [endCaptureListening])

  useEffect(() => {
    if (
      coordState === 'processing' ||
      coordState === 'updating_preference' ||
      coordState === 'recovering' ||
      coordState === 'paused'
    ) {
      suspendCapture(coordState)
    } else if (coordState === 'listening' && captureState === 'suspended') {
      resumeCaptureListening()
    }
  }, [captureState, coordState, resumeCaptureListening, suspendCapture])

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      generationRef.current += 1
      abortCtrlRef.current?.abort()
      endListeningRef.current()
    }
  }, [householdId])

  const startConversation = useCallback(async () => {
    generationRef.current += 1
    const gen = generationRef.current
    setCoordState('starting')
    setError(null)
    setPendingRecovery(null)
    clearSuspensionOwners()

    try {
      const desiredAsk = readStoredAskBeforeSaving(userId, householdId)
      const sess = await startOrResumeConversationSession(householdId, {
        timezone: householdTimezone,
        resume_existing: true,
        ask_before_saving: desiredAsk,
      })
      if (generationRef.current !== gen || !mountedRef.current) return
      updateSession(sess)
      setPreferredAskBeforeSaving(sess.ask_before_saving)
      writeStoredAskBeforeSaving(userId, householdId, sess.ask_before_saving)

      if (!sttEnabled) {
        setCoordState('paused')
        return
      }

      const micStarted = await startCaptureListening()
      if (generationRef.current !== gen || !mountedRef.current) return
      if (!micStarted) {
        setCoordState('error')
        return
      }
      setCoordState('listening')
    } catch (err) {
      if (generationRef.current !== gen || !mountedRef.current) return
      const msg = err instanceof Error ? err.message : 'Failed to start conversation.'
      setError(msg)
      setCoordState('error')
    }
  }, [
    clearSuspensionOwners,
    householdId,
    householdTimezone,
    startCaptureListening,
    sttEnabled,
    updateSession,
    userId,
  ])

  const pauseMicrophone = useCallback(() => {
    addSuspensionOwner('manual')
    suspendCapture('manual')
    setCoordState('paused')
  }, [addSuspensionOwner, suspendCapture])

  const resumeMicrophone = useCallback(() => {
    if (!sttEnabled) return
    deleteSuspensionOwner('manual')
    if (suspensionOwnersRef.current.size === 0 && sessionRef.current) {
      setCoordState('listening')
      resumeCaptureListening()
    }
  }, [deleteSuspensionOwner, resumeCaptureListening, sttEnabled])

  const setAskBeforeSaving = useCallback(
    async (askBeforeSaving: boolean) => {
      const activeSession = sessionRef.current
      if (!activeSession || inFlightTurnRef.current) return
      const gen = generationRef.current
      setCoordState('updating_preference')
      setError(null)

      try {
        const updated = await updateConversationSessionPolicy(
          householdId,
          activeSession.conversation_id,
          {
            ask_before_saving: askBeforeSaving,
            expected_revision: activeSession.revision,
          }
        )
        if (generationRef.current !== gen || !mountedRef.current) return
        updateSession(updated)
        setPreferredAskBeforeSaving(updated.ask_before_saving)
        writeStoredAskBeforeSaving(userId, householdId, updated.ask_before_saving)
        setCoordState(
          suspensionOwnersRef.current.size === 0 ? 'listening' : 'paused'
        )
      } catch (err) {
        if (generationRef.current !== gen || !mountedRef.current) return
        setPreferredAskBeforeSaving(activeSession.ask_before_saving)
        setError(
          err instanceof Error ? err.message : 'Failed to update confirmation preference.'
        )
        setCoordState(
          suspensionOwnersRef.current.size === 0 ? 'listening' : 'paused'
        )
      }
    },
    [householdId, updateSession, userId]
  )

  const retryPendingTurn = useCallback(async () => {
    if (!pendingRecovery) return
    const gen = generationRef.current
    await executeTurn(
      pendingRecovery.turnId,
      pendingRecovery.text,
      pendingRecovery.expectedRevision,
      gen
    )
  }, [executeTurn, pendingRecovery])

  const reconcileSession = useCallback(async () => {
    const activeSession = sessionRef.current
    if (!activeSession) return
    const gen = generationRef.current
    try {
      const latest = await getConversationSession(
        householdId,
        activeSession.conversation_id
      )
      if (generationRef.current !== gen || !mountedRef.current) return
      updateSession(latest)
      setPendingRecovery(null)
      setError(null)
      if (latest.status === 'active') {
        setCoordState(
          suspensionOwnersRef.current.size === 0 ? 'listening' : 'paused'
        )
      } else {
        endCaptureListening()
        setCoordState('ended')
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(
          err instanceof Error ? err.message : 'Failed to reconcile session state.'
        )
      }
    }
  }, [endCaptureListening, householdId, updateSession])

  const acquireSuspension = useCallback(
    (owner: string) => {
      addSuspensionOwner(owner)
      suspendCapture(owner)
      if (sessionRef.current && !inFlightTurnRef.current) {
        setCoordState('paused')
      }
    },
    [addSuspensionOwner, suspendCapture]
  )

  const releaseSuspension = useCallback(
    (owner: string) => {
      deleteSuspensionOwner(owner)
      if (
        suspensionOwnersRef.current.size === 0 &&
        sessionRef.current &&
        !inFlightTurnRef.current
      ) {
        setCoordState('listening')
        resumeCaptureListening()
      }
    },
    [deleteSuspensionOwner, resumeCaptureListening]
  )

  const prevSpeechStateRef = useRef<SpeechPlaybackState>('idle')
  useEffect(() => {
    const prev = prevSpeechStateRef.current
    prevSpeechStateRef.current = speechPlayerState
    if (
      (prev === 'generating' || prev === 'playing') &&
      (speechPlayerState === 'stopped' ||
        speechPlayerState === 'idle' ||
        speechPlayerState === 'muted' ||
        speechPlayerState === 'error')
    ) {
      releaseSuspension('speech')
    }
  }, [speechPlayerState, releaseSuspension])

  const toggleSpeakerMute = useCallback(() => {
    toggleSpeechMute()
    if (!isSpeakerMuted) {
      releaseSuspension('speech')
    }
  }, [isSpeakerMuted, releaseSuspension, toggleSpeechMute])

  const stopSpeaking = useCallback(() => {
    stopSpeech()
    releaseSuspension('speech')
  }, [releaseSuspension, stopSpeech])

  const retrySpeechPlayback = useCallback(async () => {
    if (!ttsEnabled || !lastResponseEvent || !lastResponseEvent.speakableText.trim()) return
    addSuspensionOwner('speech')
    setCoordState('paused')
    await playSpeech(
      {
        text: lastResponseEvent.speakableText,
        voice: 'af_heart',
        speed: 1,
        response_kind: lastResponseEvent.resultKind,
      },
      lastResponseEvent.responseId
    )
  }, [addSuspensionOwner, lastResponseEvent, playSpeech, ttsEnabled])

  const submitTypedTurn = useCallback(
    async (rawText: string): Promise<boolean> => {
      const text = rawText.trim()
      if (!text || inFlightTurnRef.current) return false

      let activeSession = sessionRef.current
      if (!activeSession) {
        generationRef.current += 1
        const gen = generationRef.current
        setCoordState('starting')
        setError(null)
        try {
          const desiredAsk = readStoredAskBeforeSaving(userId, householdId)
          activeSession = await startOrResumeConversationSession(householdId, {
            timezone: householdTimezone,
            resume_existing: true,
            ask_before_saving: desiredAsk,
          })
          if (generationRef.current !== gen || !mountedRef.current) return false
          updateSession(activeSession)
          setPreferredAskBeforeSaving(activeSession.ask_before_saving)
          writeStoredAskBeforeSaving(userId, householdId, activeSession.ask_before_saving)
        } catch (err) {
          if (mountedRef.current) {
            setError(
              err instanceof Error ? err.message : 'Failed to start conversation.'
            )
            setCoordState('error')
          }
          return false
        }
      }

      const turnId =
        typeof crypto !== 'undefined' && crypto.randomUUID
          ? crypto.randomUUID()
          : `typed-${Date.now()}`
      const gen = generationRef.current
      setMessages((prev) => [
        ...prev,
        {
          id: `user-${turnId}`,
          role: 'user',
          text,
          provenance: 'typed',
          timestamp: new Date().toISOString(),
        },
      ])
      return executeTurn(turnId, text, activeSession.revision, gen)
    },
    [executeTurn, householdId, householdTimezone, updateSession, userId]
  )

  const activeCaption: ActiveSpeechCaption | null =
    lastResponseEvent &&
    (speechPlayerState === 'generating' ||
      speechPlayerState === 'playing' ||
      speechPlayerState === 'stopped')
      ? {
          responseId: lastResponseEvent.responseId,
          text: lastResponseEvent.speakableText,
          status:
            speechPlayerState === 'generating'
              ? 'generating'
              : speechPlayerState === 'playing'
                ? 'speaking'
                : 'stopped',
        }
      : null

  const effectiveState: CoordinatorState =
    coordState === 'listening' && captureState === 'error'
      ? 'error'
      : coordState === 'listening' && captureState === 'suspended'
        ? 'paused'
        : coordState === 'listening' &&
            (captureState === 'capturing' || captureState === 'transcribing')
          ? captureState
          : coordState

  return {
    state: effectiveState,
    session,
    messages,
    audioLevel: captureAudioLevel,
    audioPitch: captureAudioPitch,
    captureState,
    captureDiagnostics,
    error: error || captureError,
    pendingRecovery,
    lastResponseEvent,
    speechState: speechPlayerState,
    isSpeakerMuted,
    speechError: speechPlayerError,
    activeCaption,
    preferredAskBeforeSaving,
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
    clearError: () => {
      setError(null)
      clearCaptureError()
      clearSpeechError()
    },
  }
}
