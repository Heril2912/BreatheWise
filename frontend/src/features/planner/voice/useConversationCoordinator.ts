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
  const deliveredResponseIdsRef = useRef<Set<string>>(new Set())
  const mountedRef = useRef(true)

  const speechPlayer = useSpeechPlayer({
    householdId,
    isRecording: false,
  })
  const speechPlayerRef = useRef(speechPlayer)
  speechPlayerRef.current = speechPlayer

  const updateSession = useCallback((next: ConversationSessionOut | null) => {
    sessionRef.current = next
    if (mountedRef.current) {
      setSession(next)
    }
  }, [])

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

        // Update authoritative session revision/preference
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

        // Automatically synthesize & speak if not muted and not already delivered
        const activeSpeechPlayer = speechPlayerRef.current
        if (
          !activeSpeechPlayer.isMuted &&
          responseEvent.speakableText.trim() &&
          !deliveredResponseIdsRef.current.has(responseEvent.responseId)
        ) {
          deliveredResponseIdsRef.current.add(responseEvent.responseId)
          // Acquire speech suspension BEFORE releasing processing so mic never restarts in between
          suspensionOwnersRef.current.add('speech')
          setCoordState('paused')
          void activeSpeechPlayer.play(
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
    [householdId, onActivityApplied, onResponseReady, updateSession]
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
      // If suspended for speech, allow barge-in finalized transcript; otherwise ignore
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
        speechPlayer.stop()
        suspensionOwnersRef.current.delete('speech')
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
    [executeTurn, speechPlayer]
  )

  const handleBargeInDetected = useCallback(() => {
    speechPlayer.stop()
    suspensionOwnersRef.current.delete('speech')
    setCoordState('capturing')
  }, [speechPlayer])

  const capture = useContinuousCapture({
    householdId,
    sessionId: session?.conversation_id ?? 'inactive',
    allowBargeInWhileSuspended:
      speechPlayer.state === 'playing' &&
      suspensionOwnersRef.current.has('speech') &&
      !suspensionOwnersRef.current.has('manual'),
    onBargeInDetected: handleBargeInDetected,
    onFinalizedTranscript: handleFinalizedTranscript,
  })

  // Sync capture suspension with coordinator processing/recovery/paused states
  useEffect(() => {
    if (
      coordState === 'processing' ||
      coordState === 'updating_preference' ||
      coordState === 'recovering' ||
      coordState === 'paused'
    ) {
      capture.suspendCapture(coordState)
    } else if (coordState === 'listening' && capture.state === 'suspended') {
      capture.resumeListening()
    }
  }, [coordState, capture])

  const endListeningRef = useRef(capture.endListening)
  endListeningRef.current = capture.endListening

  // Cleanup on household change or unmount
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
    suspensionOwnersRef.current.clear()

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

      const micStarted = await capture.startListening()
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
  }, [capture, householdId, householdTimezone, updateSession])

  const endConversation = useCallback(async () => {
    generationRef.current += 1
    abortCtrlRef.current?.abort()
    capture.endListening()
    suspensionOwnersRef.current.clear()
    setPendingRecovery(null)

    const activeSession = sessionRef.current
    updateSession(null)
    setCoordState('ended')
    speechPlayer.stop()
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
  }, [capture, householdId, updateSession])

  const pauseMicrophone = useCallback(() => {
    suspensionOwnersRef.current.add('manual')
    capture.suspendCapture('manual')
    setCoordState('paused')
  }, [capture])

  const resumeMicrophone = useCallback(() => {
    suspensionOwnersRef.current.delete('manual')
    if (suspensionOwnersRef.current.size === 0 && sessionRef.current) {
      setCoordState('listening')
      capture.resumeListening()
    }
  }, [capture])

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
        capture.endListening()
        setCoordState('ended')
      }
    } catch (err) {
      if (mountedRef.current) {
        setError(
          err instanceof Error ? err.message : 'Failed to reconcile session state.'
        )
      }
    }
  }, [capture, householdId, updateSession])

  const acquireSuspension = useCallback(
    (owner: string) => {
      suspensionOwnersRef.current.add(owner)
      capture.suspendCapture(owner)
      if (sessionRef.current && !inFlightTurnRef.current) {
        setCoordState('paused')
      }
    },
    [capture]
  )

  const releaseSuspension = useCallback(
    (owner: string) => {
      suspensionOwnersRef.current.delete(owner)
      if (
        suspensionOwnersRef.current.size === 0 &&
        sessionRef.current &&
        !inFlightTurnRef.current
      ) {
        setCoordState('listening')
        capture.resumeListening()
      }
    },
    [capture]
  )

  // Release 'speech' suspension when playback finishes, stops, mutes, or errors
  const prevSpeechStateRef = useRef<SpeechPlaybackState>('idle')
  useEffect(() => {
    const prev = prevSpeechStateRef.current
    prevSpeechStateRef.current = speechPlayer.state
    if (
      (prev === 'generating' || prev === 'playing') &&
      (speechPlayer.state === 'stopped' ||
        speechPlayer.state === 'idle' ||
        speechPlayer.state === 'muted' ||
        speechPlayer.state === 'error')
    ) {
      releaseSuspension('speech')
    }
  }, [speechPlayer.state, releaseSuspension])

  const toggleSpeakerMute = useCallback(() => {
    speechPlayer.toggleMute()
    if (!speechPlayer.isMuted) {
      // Becoming muted: release speech suspension if held
      releaseSuspension('speech')
    }
  }, [speechPlayer, releaseSuspension])

  const stopSpeaking = useCallback(() => {
    speechPlayer.stop()
    releaseSuspension('speech')
  }, [speechPlayer, releaseSuspension])

  const retrySpeechPlayback = useCallback(async () => {
    if (!lastResponseEvent || !lastResponseEvent.speakableText.trim()) return
    suspensionOwnersRef.current.add('speech')
    setCoordState('paused')
    await speechPlayer.play(
      {
        text: lastResponseEvent.speakableText,
        voice: 'af_heart',
        speed: 1,
        response_kind: lastResponseEvent.resultKind,
      },
      lastResponseEvent.responseId
    )
  }, [lastResponseEvent, speechPlayer])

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
    [executeTurn, householdId, householdTimezone, updateSession]
  )

  const activeCaption: ActiveSpeechCaption | null =
    lastResponseEvent &&
    (speechPlayer.state === 'generating' ||
      speechPlayer.state === 'playing' ||
      speechPlayer.state === 'stopped')
      ? {
          responseId: lastResponseEvent.responseId,
          text: lastResponseEvent.speakableText,
          status:
            speechPlayer.state === 'generating'
              ? 'generating'
              : speechPlayer.state === 'playing'
                ? 'speaking'
                : 'stopped',
        }
      : null

  const effectiveState: CoordinatorState =
    coordState === 'listening' && capture.state === 'error'
      ? 'error'
      : coordState === 'listening' && capture.state === 'suspended'
        ? 'paused'
        : coordState === 'listening' &&
            (capture.state === 'capturing' || capture.state === 'transcribing')
          ? capture.state
          : coordState

  return {
    state: effectiveState,
    session,
    messages,
    audioLevel: capture.audioLevel,
    audioPitch: capture.audioPitch,
    captureState: capture.state,
    captureDiagnostics: capture.diagnostics,
    error: error || capture.error,
    pendingRecovery,
    lastResponseEvent,
    speechState: speechPlayer.state,
    isSpeakerMuted: speechPlayer.isMuted,
    speechError: speechPlayer.error,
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
      capture.clearError()
      speechPlayer.clearError()
    },
  }
}
