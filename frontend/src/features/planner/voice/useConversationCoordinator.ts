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
  type ConversationSessionOut,
  type ConversationTurnResponse,
  type ConversationTurnResultKind,
} from '../../../api/assistant'
import {
  useContinuousCapture,
  type FinalizedTranscriptEvent,
} from './useContinuousCapture'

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
  resultKind?: ConversationTurnResultKind
  proposalId?: string | null
  appliedActivityId?: string | null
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
  onActivityApplied?: () => void | Promise<void>
  onResponseReady?: (event: ConversationResponseEvent) => void
}

export interface UseConversationCoordinatorReturn {
  state: CoordinatorState
  session: ConversationSessionOut | null
  messages: ConversationMessageItem[]
  audioLevel: number
  error: string | null
  pendingRecovery: PendingTurnRecovery | null
  lastResponseEvent: ConversationResponseEvent | null
  startConversation: () => Promise<void>
  endConversation: () => Promise<void>
  pauseMicrophone: () => void
  resumeMicrophone: () => void
  setAskBeforeSaving: (askBeforeSaving: boolean) => Promise<void>
  retryPendingTurn: () => Promise<void>
  reconcileSession: () => Promise<void>
  acquireSuspension: (owner: string) => void
  releaseSuspension: (owner: string) => void
  clearError: () => void
}

export function useConversationCoordinator({
  householdId,
  onActivityApplied,
  onResponseReady,
}: UseConversationCoordinatorOptions): UseConversationCoordinatorReturn {
  const [coordState, setCoordState] = useState<CoordinatorState>('idle')
  const [session, setSession] = useState<ConversationSessionOut | null>(null)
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
  const mountedRef = useRef(true)

  const updateSession = useCallback((next: ConversationSessionOut | null) => {
    sessionRef.current = next
    if (mountedRef.current) {
      setSession(next)
    }
  }, [])

  const executeTurn = useCallback(
    async (turnId: string, text: string, expectedRevision: number, gen: number) => {
      const activeSession = sessionRef.current
      if (!activeSession || generationRef.current !== gen || inFlightTurnRef.current) {
        return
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
          },
          ctrl.signal
        )

        if (generationRef.current !== gen || !mountedRef.current) return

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
            proposalId: resp.proposal_id,
            appliedActivityId: resp.applied_activity_id,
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

        if (suspensionOwnersRef.current.size === 0) {
          setCoordState('listening')
        } else {
          setCoordState('paused')
        }
      } catch (err) {
        if (generationRef.current !== gen || !mountedRef.current) return
        if (err instanceof DOMException && err.name === 'AbortError') return

        const msg =
          err instanceof Error
            ? err.message
            : 'Turn submission failed; state may need reconciliation.'
        setError(msg)
        setPendingRecovery({ turnId, text, expectedRevision })
        setCoordState('recovering')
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
      if (inFlightTurnRef.current || suspensionOwnersRef.current.size > 0) {
        return
      }
      const gen = generationRef.current
      setMessages((prev) => [
        ...prev,
        {
          id: `user-${event.utteranceId}`,
          role: 'user',
          text: event.text,
          timestamp: event.capturedAt,
        },
      ])
      void executeTurn(event.utteranceId, event.text, activeSession.revision, gen)
    },
    [executeTurn]
  )

  const capture = useContinuousCapture({
    householdId,
    sessionId: session?.conversation_id ?? 'inactive',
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

  // Cleanup on household change or unmount
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      generationRef.current += 1
      abortCtrlRef.current?.abort()
      capture.endListening()
    }
  }, [householdId, capture.endListening])

  const startConversation = useCallback(async () => {
    generationRef.current += 1
    const gen = generationRef.current
    setCoordState('starting')
    setError(null)
    setPendingRecovery(null)
    suspensionOwnersRef.current.clear()

    try {
      const sess = await startOrResumeConversationSession(householdId, {
        resume_existing: true,
      })
      if (generationRef.current !== gen || !mountedRef.current) return
      updateSession(sess)

      await capture.startListening()
      if (generationRef.current !== gen || !mountedRef.current) return
      setCoordState('listening')
    } catch (err) {
      if (generationRef.current !== gen || !mountedRef.current) return
      const msg = err instanceof Error ? err.message : 'Failed to start conversation.'
      setError(msg)
      setCoordState('error')
    }
  }, [capture, householdId, updateSession])

  const endConversation = useCallback(async () => {
    generationRef.current += 1
    abortCtrlRef.current?.abort()
    capture.endListening()
    suspensionOwnersRef.current.clear()
    setPendingRecovery(null)

    const activeSession = sessionRef.current
    updateSession(null)
    setCoordState('ended')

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
        setCoordState(
          suspensionOwnersRef.current.size === 0 ? 'listening' : 'paused'
        )
      } catch (err) {
        if (generationRef.current !== gen || !mountedRef.current) return
        setError(
          err instanceof Error ? err.message : 'Failed to update confirmation preference.'
        )
        setCoordState('recovering')
      }
    },
    [householdId, updateSession]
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

  const effectiveState: CoordinatorState =
    coordState === 'listening' &&
    (capture.state === 'capturing' || capture.state === 'transcribing')
      ? capture.state
      : coordState

  return {
    state: effectiveState,
    session,
    messages,
    audioLevel: capture.audioLevel,
    error: error || capture.error,
    pendingRecovery,
    lastResponseEvent,
    startConversation,
    endConversation,
    pauseMicrophone,
    resumeMicrophone,
    setAskBeforeSaving,
    retryPendingTurn,
    reconcileSession,
    acquireSuspension,
    releaseSuspension,
    clearError: () => {
      setError(null)
      capture.clearError()
    },
  }
}
