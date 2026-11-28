import {
  useState,
  useEffect,
  useRef,
  useMemo,
  type KeyboardEvent as ReactKeyboardEvent,
} from 'react'
import {
  applyProposal,
  rejectProposal,
  type AssistantInterpretationResponse,
  type ValidatedPreviewOperation,
  type AssistantClarifyResponse,
  type AssistantQueryResponse,
} from '../../api/assistant'
import { ApiError } from '../../api/client'
import { isAssistantMocked } from '../../shared/featureFlags'
import {
  formatTimeInTimeZone,
  formatYmdDisplay,
  getHhMmInTimeZone,
  formatYmdInTimeZone,
} from '../../shared/dateTime'
import { PLANNER_DRAFT_STORAGE_KEY } from '../planner/PlannerPage'
import type { ActivityFormPrefill } from '../planner/ActivityFormModal'
import { SpeakingOrb, type SpeakingOrbState } from '../../components/SpeakingOrb'
import {
  DualRailSidebar,
  type SidebarHouseholdContext,
  type SidebarUserContext,
} from '../navigation/DualRailSidebar'
import {
  useConversationCoordinator,
  type CoordinatorState,
} from '../planner/voice/useConversationCoordinator'
import './AssistantPage.css'

export interface AssistantPageProps {
  onNavigate: (route: string) => void
  household?: SidebarHouseholdContext
  availableHouseholds?: SidebarHouseholdContext[]
  onSelectHousehold?: (householdId: string) => void
  currentUser?: SidebarUserContext
  onSignOut?: () => void
  onActivityApplied?: () => void | Promise<void>
  isFixture?: boolean
}

const FIXTURE_PREVIEW: AssistantInterpretationResponse = {
  result_kind: 'proposal_preview',
  workflow_id: 'wf-demo-1',
  workflow_revision: 1,
  proposal_id: 'prop-demo-1',
  household_id: 'hh-sharma-123',
  actor_user_id: 'usr-1',
  status: 'pending_review',
  review_required: true,
  expires_at: '2026-11-28T18:00:00Z',
  assistant_message: 'I drafted Evening park walk for 5:30 PM today. Ready to save?',
  operation: {
    operation: 'create_activity',
    title: 'Evening park walk',
    description: 'Stroller route by the lake when air stays comfortable.',
    location: 'Cubbon Park',
    subject_type: 'adult',
    schedule_type: 'exact_time',
    scheduled_date: '2026-11-28',
    scheduled_start: '2026-11-28T12:00:00Z',
    duration_minutes: 45,
    raw_time_expression: '5:30 PM',
    evidence: [],
  },
}

const STARTER_PROMPTS = [
  'Schedule yoga tomorrow at 7 AM',
  "What's on our schedule today?",
  'Move evening walk to 6 PM',
]

function getPreviewTitle(op: ValidatedPreviewOperation): string {
  switch (op.operation) {
    case 'create_activity':
      return op.title
    case 'update_activity': {
      const nextTitle = op.proposed_changes.title
      if (typeof nextTitle === 'string' && nextTitle.trim()) return nextTitle
      const prevTitle = op.before_state.title
      if (typeof prevTitle === 'string' && prevTitle.trim()) return prevTitle
      return 'Scheduled update'
    }
    case 'cancel_activity':
    case 'complete_activity':
    case 'reopen_activity':
    case 'report_progress':
    case 'correct_progress':
      return op.activity_title
  }
}

function getOperationBadgeLabel(op: ValidatedPreviewOperation): string {
  switch (op.operation) {
    case 'create_activity':
      return 'New activity'
    case 'update_activity':
      return 'Update activity'
    case 'cancel_activity':
      return 'Cancel activity'
    case 'complete_activity':
      return 'Complete activity'
    case 'reopen_activity':
      return 'Reopen activity'
    case 'report_progress':
      return 'Log progress'
    case 'correct_progress':
      return 'Correct progress'
  }
}

function getConfirmActionLabel(op: ValidatedPreviewOperation): string {
  switch (op.operation) {
    case 'create_activity':
      return 'Confirm & Save'
    case 'update_activity':
      return 'Confirm change'
    case 'cancel_activity':
      return 'Confirm Cancel'
    case 'complete_activity':
      return 'Confirm Completion'
    case 'reopen_activity':
      return 'Confirm Reopen'
    case 'report_progress':
      return 'Log Progress'
    case 'correct_progress':
      return 'Save Correction'
  }
}

interface CompactSummaryRow {
  label: string
  value: string
}

function formatReadableDay(ymd: string | null | undefined): string | null {
  if (!ymd) return null
  return formatYmdDisplay(ymd.slice(0, 10))
}

function extractSemanticSchedule(
  source: Record<string, unknown>,
  timeZone: string
): { date: string | null; time: string | null } {
  const startRaw = typeof source.scheduled_start === 'string' ? source.scheduled_start : null
  const dateRaw = typeof source.scheduled_date === 'string' ? source.scheduled_date : null
  if (startRaw) {
    return {
      date: formatReadableDay(formatYmdInTimeZone(startRaw, timeZone)),
      time: formatTimeInTimeZone(startRaw, timeZone),
    }
  }
  if (dateRaw) {
    return {
      date: formatReadableDay(dateRaw),
      time: 'Time not set',
    }
  }
  return { date: null, time: null }
}

function buildCompactUpdateSummary(
  op: Extract<ValidatedPreviewOperation, { operation: 'update_activity' }>,
  timeZone: string
): CompactSummaryRow[] {
  const rows: CompactSummaryRow[] = []
  const before = op.before_state || {}
  const proposed = op.proposed_changes || {}
  const cleared = new Set(op.clear_fields || [])

  if (typeof proposed.title === 'string' && proposed.title !== before.title) {
    const prev = typeof before.title === 'string' && before.title ? before.title : 'Not set'
    rows.push({ label: 'Title', value: `${prev} → ${proposed.title}` })
  }

  const beforeSched = extractSemanticSchedule(before, timeZone)
  const mergedAfter: Record<string, unknown> = { ...before, ...proposed }
  if (cleared.has('scheduled_start') || cleared.has('scheduled_end')) {
    delete mergedAfter.scheduled_start
    delete mergedAfter.scheduled_end
  }
  if (cleared.has('scheduled_date')) {
    delete mergedAfter.scheduled_date
    delete mergedAfter.scheduled_start
    delete mergedAfter.scheduled_end
  }
  if (typeof proposed.scheduled_start === 'string') {
    delete mergedAfter.scheduled_date
  } else if (typeof proposed.scheduled_date === 'string') {
    delete mergedAfter.scheduled_start
    delete mergedAfter.scheduled_end
  }
  const afterSched = extractSemanticSchedule(mergedAfter, timeZone)

  const dateChanged = beforeSched.date !== afterSched.date
  const timeChanged = beforeSched.time !== afterSched.time

  if (dateChanged) {
    rows.push({
      label: 'Date',
      value: `${beforeSched.date || 'No date yet'} → ${afterSched.date || 'Removed'}`,
    })
  } else if (timeChanged && afterSched.date) {
    rows.push({ label: 'Date', value: afterSched.date })
  }

  if (timeChanged) {
    rows.push({
      label: 'Time',
      value: `${beforeSched.time || 'Time not set'} → ${afterSched.time || 'Removed'}`,
    })
  }

  if (cleared.has('location') && before.location) {
    rows.push({ label: 'Location', value: `${String(before.location)} → Removed` })
  } else if (typeof proposed.location === 'string' && proposed.location !== before.location) {
    const prev = typeof before.location === 'string' && before.location ? before.location : 'Not set'
    rows.push({ label: 'Location', value: `${prev} → ${proposed.location}` })
  }

  if (typeof proposed.duration_minutes === 'number' && proposed.duration_minutes !== before.duration_minutes) {
    const prev = typeof before.duration_minutes === 'number' ? `${before.duration_minutes} min` : 'Not set'
    rows.push({ label: 'Duration', value: `${prev} → ${proposed.duration_minutes} min` })
  }

  if (typeof proposed.status === 'string' && proposed.status !== before.status) {
    const prev = typeof before.status === 'string' ? before.status : 'planned'
    rows.push({ label: 'Status', value: `${prev} → ${proposed.status}` })
  }

  return rows
}

function getTruthfulStatusLabel(
  state: CoordinatorState,
  speechState: string,
  isSpeakerMuted: boolean,
  hasMicError: boolean,
  isFixtureMode: boolean
): string {
  if (isFixtureMode) return 'Fixture preview'
  if (speechState === 'playing') return 'Speaking'
  if (speechState === 'generating') return 'Preparing voice...'
  if (hasMicError) return 'Microphone unavailable — type instead'
  switch (state) {
    case 'idle':
      return 'Tap mic or type to start'
    case 'starting':
      return 'Connecting...'
    case 'listening':
      return isSpeakerMuted ? 'Listening (speaker muted)' : 'Listening'
    case 'capturing':
      return 'Hearing you...'
    case 'transcribing':
      return 'Transcribing...'
    case 'processing':
      return 'Thinking...'
    case 'updating_preference':
      return 'Updating setting...'
    case 'paused':
      return 'Mic paused'
    case 'recovering':
      return 'Needs retry or reconcile'
    case 'error':
      return 'Attention needed'
    case 'ended':
      return 'Conversation ended'
  }
}

function buildCreatePrefill(
  op: Extract<ValidatedPreviewOperation, { operation: 'create_activity' }>,
  timeZone: string
): ActivityFormPrefill {
  const date =
    op.scheduled_date ||
    (op.scheduled_start ? formatYmdInTimeZone(op.scheduled_start, timeZone) : undefined)
  const time = op.scheduled_start ? getHhMmInTimeZone(op.scheduled_start, timeZone) : undefined
  const endTime = op.scheduled_end ? getHhMmInTimeZone(op.scheduled_end, timeZone) : undefined

  return {
    title: op.title,
    description: op.description || undefined,
    location: op.location || undefined,
    date,
    time,
    endTime,
    durationMinutes: op.duration_minutes ?? undefined,
    subjectType: op.subject_type,
    subjectChildId: op.subject_child_id || undefined,
  }
}

export function AssistantPage({
  onNavigate,
  household = { id: 'hh-sharma-123', name: 'Sharma Residence', timezone: 'Asia/Kolkata' },
  availableHouseholds = [],
  onSelectHousehold,
  currentUser = { id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' },
  onSignOut,
  onActivityApplied,
  isFixture = false,
}: AssistantPageProps) {
  const isFixtureMode = isFixture || isAssistantMocked()
  const timeZone = household.timezone || 'UTC'

  const coordinator = useConversationCoordinator({
    householdId: household.id,
    userId: currentUser.id,
    householdTimezone: timeZone,
    onActivityApplied,
  })
  const { startConversation, acquireSuspension, releaseSuspension } = coordinator

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [composerOpen, setComposerOpen] = useState(false)
  const [typedInput, setTypedInput] = useState('')
  const [submittingTyped, setSubmittingTyped] = useState(false)
  const [tipDismissed, setTipDismissed] = useState(false)

  // Proposal action tracking keyed by proposal_id
  const [proposalOutcomes, setProposalOutcomes] = useState<
    Record<string, { status: 'applied' | 'rejected'; activityId?: string | null; message: string }>
  >({})
  const [proposalActionBusy, setProposalActionBusy] = useState(false)
  const [proposalError, setProposalError] = useState<string | null>(null)
  const [dismissedCardIds, setDismissedCardIds] = useState<Record<string, boolean>>({})

  // Fixture-mode conversation state
  const [fixtureMessages, setFixtureMessages] = useState<
    Array<{ id: string; role: 'user' | 'assistant'; text: string }>
  >([
    {
      id: 'fix-u1',
      role: 'user',
      text: 'Schedule an evening park walk at 5:30 PM',
    },
    {
      id: 'fix-a1',
      role: 'assistant',
      text: 'I drafted Evening park walk for 5:30 PM today. Ready to save?',
    },
  ])
  const [fixtureDraft, setFixtureDraft] = useState<AssistantInterpretationResponse | null>(
    FIXTURE_PREVIEW
  )
  const [fixtureSaved, setFixtureSaved] = useState(false)

  const workspaceRef = useRef<HTMLDivElement | null>(null)
  const menuToggleRef = useRef<HTMLButtonElement | null>(null)
  const typedInputRef = useRef<HTMLTextAreaElement | null>(null)
  const threadRef = useRef<HTMLElement | null>(null)
  const threadEndRef = useRef<HTMLDivElement | null>(null)
  const isNearBottomRef = useRef(true)
  const [hasNewMessages, setHasNewMessages] = useState(false)
  const autoStartAttemptedRef = useRef<string | null>(null)

  // Reset local review state cleanly when switching households
  useEffect(() => {
    setProposalOutcomes({})
    setDismissedCardIds({})
    setProposalError(null)
    setTypedInput('')
    setComposerOpen(false)
  }, [household.id])

  // Make workspace inert while navigation drawer is open
  useEffect(() => {
    const el = workspaceRef.current
    if (!el) return
    if (drawerOpen) {
      el.setAttribute('inert', '')
    } else {
      el.removeAttribute('inert')
    }
  }, [drawerOpen])

  // Auto-start only if mic permission is already granted (no unsolicited permission popup)
  useEffect(() => {
    if (isFixtureMode) return
    if (autoStartAttemptedRef.current === household.id) return
    autoStartAttemptedRef.current = household.id

    let cancelled = false
    const checkAndStart = async () => {
      if (typeof navigator !== 'undefined' && navigator.permissions?.query) {
        try {
          const perm = await navigator.permissions.query({
            name: 'microphone' as PermissionName,
          })
          if (!cancelled && perm.state === 'granted') {
            await startConversation()
          }
        } catch {
          // Permissions API unavailable -> wait cleanly for user tap/type
        }
      }
    }
    void checkAndStart()
    return () => {
      cancelled = true
    }
  }, [household.id, isFixtureMode, startConversation])

  // Suspend mic capture when typed composer is open
  useEffect(() => {
    if (isFixtureMode) return
    if (composerOpen) {
      acquireSuspension('keyboard')
      setTimeout(() => typedInputRef.current?.focus(), 20)
    } else {
      releaseSuspension('keyboard')
    }
  }, [composerOpen, isFixtureMode, acquireSuspension, releaseSuspension])

  const dialogueItems = useMemo(() => {
    if (isFixtureMode) {
      return fixtureMessages.map((m, idx) => ({
        id: m.id,
        role: m.role,
        text: m.text,
        interpretationResult:
          idx === fixtureMessages.length - 1 && m.role === 'assistant'
            ? fixtureDraft
            : null,
        resultKind: undefined as string | undefined,
        proposalId: undefined as string | null | undefined,
        workflowRevision: undefined as number | null | undefined,
      }))
    }
    return coordinator.messages.map((m) => ({
      id: m.id,
      role: m.role,
      text: m.text,
      interpretationResult: m.interpretationResult ?? null,
      resultKind: m.resultKind,
      proposalId: m.proposalId,
      workflowRevision: m.workflowRevision,
    }))
  }, [isFixtureMode, fixtureMessages, fixtureDraft, coordinator.messages])

  // Track historical proposal resolution/superseding across turns
  const historicalProposalState = useMemo(() => {
    const map: Record<string, { status: 'applied' | 'rejected' | 'superseded'; message?: string }> = {}
    let lastPendingId: string | null = null
    for (const m of coordinator.messages) {
      if (m.resultKind === 'awaiting_confirmation' && m.proposalId) {
        if (lastPendingId && lastPendingId !== m.proposalId && !map[lastPendingId]) {
          map[lastPendingId] = { status: 'superseded', message: 'Superseded by a newer draft.' }
        }
        lastPendingId = m.proposalId
      } else if (m.resultKind === 'applied' && m.proposalId) {
        map[m.proposalId] = { status: 'applied', message: m.text }
        if (lastPendingId === m.proposalId) lastPendingId = null
      } else if (m.resultKind === 'rejected' && m.proposalId) {
        map[m.proposalId] = { status: 'rejected', message: m.text }
        if (lastPendingId === m.proposalId) lastPendingId = null
      }
    }
    return map
  }, [coordinator.messages])

  // Keep conversation feed scrolled when user is near bottom; otherwise offer New messages affordance
  const handleThreadScroll = () => {
    const el = threadRef.current
    if (!el) return
    const near = el.scrollHeight - el.scrollTop - el.clientHeight < 56
    isNearBottomRef.current = near
    if (near) setHasNewMessages(false)
  }

  const scrollToBottom = () => {
    const el = threadRef.current
    if (!el) return
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.scrollTo({ top: el.scrollHeight, behavior: reduced ? 'auto' : 'smooth' })
    isNearBottomRef.current = true
    setHasNewMessages(false)
  }

  useEffect(() => {
    if (dialogueItems.length === 0) return
    if (isNearBottomRef.current) {
      const reduced =
        typeof window !== 'undefined' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches
      threadEndRef.current?.scrollIntoView({
        behavior: reduced ? 'auto' : 'smooth',
        block: 'nearest',
      })
    } else {
      setHasNewMessages(true)
    }
  }, [dialogueItems.length])

  const latestAssistantMessage = useMemo(() => {
    for (let i = coordinator.messages.length - 1; i >= 0; i -= 1) {
      if (coordinator.messages[i].role === 'assistant') return coordinator.messages[i]
    }
    return null
  }, [coordinator.messages])

  // Map real coordinator/speech states to preserved SpeakingOrb visual states without calling .say()
  const orbState: SpeakingOrbState = useMemo(() => {
    if (isFixtureMode) return fixtureSaved ? 'done' : 'listening'
    if (coordinator.speechState === 'playing') return 'speaking'
    if (
      coordinator.speechState === 'generating' ||
      coordinator.state === 'processing' ||
      coordinator.state === 'transcribing' ||
      coordinator.state === 'updating_preference'
    ) {
      return 'thinking'
    }
    if (latestAssistantMessage?.resultKind === 'applied' && coordinator.state !== 'capturing') {
      return coordinator.state === 'listening' ? 'listening' : 'done'
    }
    return 'listening'
  }, [
    isFixtureMode,
    fixtureSaved,
    coordinator.speechState,
    coordinator.state,
    latestAssistantMessage?.resultKind,
  ])

  const orbLevel = useMemo(() => {
    if (isFixtureMode) return 0.16
    if (coordinator.speechState === 'playing') return 0.55
    return coordinator.audioLevel
  }, [coordinator.audioLevel, coordinator.speechState, isFixtureMode])

  const statusLabel = getTruthfulStatusLabel(
    coordinator.state,
    coordinator.speechState,
    coordinator.isSpeakerMuted,
    coordinator.captureState === 'error',
    isFixtureMode
  )

  const getPlannerTargetRoute = (op?: ValidatedPreviewOperation | null): string => {
    if (!op) return '/planner'
    let targetYmd: string | null = null
    if (op.operation === 'create_activity') {
      targetYmd =
        op.scheduled_date ||
        (op.scheduled_start ? formatYmdInTimeZone(op.scheduled_start, timeZone) : null)
    } else if (op.operation === 'update_activity') {
      const nextDate = op.proposed_changes.scheduled_date ?? op.before_state.scheduled_date
      const nextStart = op.proposed_changes.scheduled_start ?? op.before_state.scheduled_start
      if (typeof nextDate === 'string' && nextDate) targetYmd = nextDate
      else if (typeof nextStart === 'string' && nextStart) {
        targetYmd = formatYmdInTimeZone(nextStart, timeZone)
      }
    }
    return targetYmd ? `/planner?date=${encodeURIComponent(targetYmd)}` : '/planner'
  }

  const handleMicToggle = async () => {
    if (isFixtureMode) return
    setProposalError(null)
    if (
      coordinator.state === 'idle' ||
      coordinator.state === 'ended' ||
      coordinator.state === 'error'
    ) {
      await coordinator.startConversation()
      return
    }
    if (coordinator.state === 'paused') {
      coordinator.resumeMicrophone()
    } else {
      coordinator.pauseMicrophone()
    }
  }

  const submitMessage = async (textToSubmit: string) => {
    const clean = textToSubmit.trim()
    if (!clean || submittingTyped) return

    if (isFixtureMode) {
      setFixtureMessages((prev) => [
        ...prev,
        { id: `fix-u-${Date.now()}`, role: 'user', text: clean },
        {
          id: `fix-a-${Date.now()}`,
          role: 'assistant',
          text: `Prepared "${clean}" in fixture mode.`,
        },
      ])
      setFixtureSaved(false)
      setFixtureDraft(FIXTURE_PREVIEW)
      setTypedInput('')
      return
    }

    setSubmittingTyped(true)
    setProposalError(null)
    const ok = await coordinator.submitTypedTurn(clean)
    setSubmittingTyped(false)
    if (ok) {
      setTypedInput('')
    }
  }

  const handleSendTyped = async (e: React.FormEvent) => {
    e.preventDefault()
    await submitMessage(typedInput)
  }

  const handleComposerKeyDown = (e: ReactKeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing || e.keyCode === 229) return
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      void submitMessage(typedInput)
    }
  }

  const handleConfirmProposal = async (
    proposalId: string,
    expectedWorkflowRevision: number,
    op: ValidatedPreviewOperation
  ) => {
    if (isFixtureMode) {
      setFixtureSaved(true)
      setFixtureMessages((prev) => [
        ...prev,
        {
          id: `fix-ok-${Date.now()}`,
          role: 'assistant',
          text: `Saved "${getPreviewTitle(op)}" (fixture).`,
        },
      ])
      return
    }
    if (!coordinator.session) {
      setProposalError('Start or resume a conversation session before confirming.')
      return
    }

    setProposalActionBusy(true)
    setProposalError(null)
    try {
      const res = await applyProposal(
        household.id,
        proposalId,
        expectedWorkflowRevision
      )
      setProposalOutcomes((prev) => ({
        ...prev,
        [proposalId]: {
          status: 'applied',
          activityId: res.activity_id,
          message: res.message || `Saved "${getPreviewTitle(op)}".`,
        },
      }))
      await coordinator.reconcileSession()
      await onActivityApplied?.()
    } catch (err) {
      setProposalError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : 'Failed to apply proposal.'
      )
    } finally {
      setProposalActionBusy(false)
    }
  }

  const handleDiscardProposal = async (
    proposalId: string,
    expectedWorkflowRevision: number,
    cardKey: string
  ) => {
    if (isFixtureMode) {
      setFixtureDraft(null)
      setFixtureMessages((prev) => [
        ...prev,
        {
          id: `fix-rej-${Date.now()}`,
          role: 'assistant',
          text: 'Proposal discarded (fixture).',
        },
      ])
      return
    }
    if (!coordinator.session) {
      setDismissedCardIds((prev) => ({ ...prev, [cardKey]: true }))
      return
    }

    setProposalActionBusy(true)
    setProposalError(null)
    try {
      const res = await rejectProposal(
        household.id,
        proposalId,
        expectedWorkflowRevision
      )
      setProposalOutcomes((prev) => ({
        ...prev,
        [proposalId]: {
          status: 'rejected',
          message: res.message || 'Proposal discarded.',
        },
      }))
      await coordinator.reconcileSession()
    } catch (err) {
      setProposalError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : 'Failed to discard proposal.'
      )
    } finally {
      setProposalActionBusy(false)
    }
  }

  const handleEditInPlanner = (
    op: Extract<ValidatedPreviewOperation, { operation: 'create_activity' }>
  ) => {
    try {
      const payload = {
        householdId: household.id,
        userId: currentUser.id,
        prefill: buildCreatePrefill(op, timeZone),
      }
      sessionStorage.setItem(PLANNER_DRAFT_STORAGE_KEY, JSON.stringify(payload))
    } catch {
      // Ignore storage failures
    }
    onNavigate('/planner')
  }

  const isSessionRunning =
    !isFixtureMode &&
    coordinator.session !== null &&
    coordinator.state !== 'idle' &&
    coordinator.state !== 'ended'
  const isMicPaused =
    coordinator.state === 'paused' ||
    coordinator.state === 'idle' ||
    coordinator.state === 'ended' ||
    coordinator.state === 'error'

  const activeErrorText =
    proposalError || coordinator.error || coordinator.speechError

  return (
    <div className="bw-assistant-voice-page">
      <div className="bw-assistant-workspace-wrap" ref={workspaceRef}>
        <a href="#bw-assistant-stage" className="skip-link">
          Skip to assistant controls
        </a>

        {/* Compact Top Bar */}
        <header className="bw-assistant-top-bar">
          <div className="bw-assistant-top-left">
            <button
              type="button"
              className="bw-assistant-back-btn"
              onClick={() => onNavigate('/planner')}
            >
              ← Planner
            </button>
            <span className="bw-assistant-household-chip" title={household.name}>
              {household.name}
            </span>
            {isFixtureMode && (
              <span className="bw-assistant-fixture-badge">Fixture Mode</span>
            )}
          </div>

          <div className="bw-assistant-top-right">
            <button
              type="button"
              className="bw-assistant-back-btn"
              onClick={() => onNavigate('/planner')}
            >
              Schedule Upcoming
            </button>
            {!isFixtureMode && (
              <label className="bw-assistant-policy-toggle">
                <input
                  type="checkbox"
                  checked={
                    coordinator.session
                      ? coordinator.session.ask_before_saving
                      : coordinator.preferredAskBeforeSaving
                  }
                  disabled={
                    !coordinator.session ||
                    coordinator.state === 'starting' ||
                    coordinator.state === 'processing' ||
                    coordinator.state === 'updating_preference'
                  }
                  onChange={(e) =>
                    void coordinator.setAskBeforeSaving(e.target.checked)
                  }
                />
                <span>Ask before saving</span>
              </label>
            )}

            <button
              ref={menuToggleRef}
              type="button"
              className="bw-assistant-menu-toggle"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={drawerOpen}
              aria-controls="bw-mobile-nav-drawer"
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                aria-hidden="true"
              >
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
          </div>
        </header>

        {/* Horizontally & Optically Centred Single-Column Interaction Stage */}
        <main
          id="bw-assistant-stage"
          className="bw-assistant-stage"
          tabIndex={-1}
        >
          {/* Left / Primary Conversation Column */}
          <div className="bw-assistant-primary-col">
            <div className="bw-assistant-heading-group">
              <h1 className="bw-assistant-page-title">Plan with me</h1>
              {dialogueItems.length === 0 && (
                <p className="bw-assistant-page-sub">
                  Talk or type naturally to add, update, check, or cancel household plans.
                </p>
              )}
            </div>

            {/* Preserved SpeakingOrb inside bounded square stage */}
            <div className={`bw-assistant-orb-stage ${dialogueItems.length > 0 ? 'is-compact' : ''}`}>
              <SpeakingOrb state={orbState} level={orbLevel} particles={64} />
            </div>

            {/* Single Truthful Live Status */}
            <div className="bw-assistant-status-row">
              <span
                className={`bw-assistant-status-pill ${
                  coordinator.state === 'listening' ||
                  coordinator.state === 'capturing' ||
                  coordinator.speechState === 'playing'
                    ? 'is-active'
                    : ''
                }`}
                role="status"
                aria-live="polite"
              >
                {statusLabel}
              </span>

              {coordinator.activeCaption &&
                (coordinator.activeCaption.status === 'generating' ||
                  coordinator.activeCaption.status === 'speaking') && (
                  <span className="bw-assistant-caption-badge">
                    {coordinator.activeCaption.status === 'generating'
                      ? 'Audio loading'
                      : 'Voice playing'}
                  </span>
                )}
            </div>

            {/* Conversation Exchange Stream: User Right (natural white, no quotes), Assistant Left */}
            <div className="bw-assistant-thread-wrap">
              <section
                ref={threadRef}
                onScroll={handleThreadScroll}
                className="bw-assistant-thread"
                aria-label="Conversation exchange"
              >
              {dialogueItems.length > 0 ? (
                dialogueItems.map((item) => {
                  const interp = item.interpretationResult
                  const showInline =
                    item.role === 'assistant' &&
                    Boolean(interp) &&
                    !dismissedCardIds[item.id] &&
                    (interp?.result_kind === 'proposal_preview' ||
                      interp?.result_kind === 'query_result' ||
                      interp?.result_kind === 'environmental_read' ||
                      interp?.result_kind === 'clarify')

                  return (
                    <div
                      key={item.id}
                      className={`bw-assistant-turn bw-assistant-turn--${item.role}`}
                    >
                      <p
                        className={
                          item.role === 'user'
                            ? 'bw-assistant-user-speech-feedback'
                            : 'bw-assistant-caption-card'
                        }
                      >
                        {item.text}
                      </p>

                      {showInline && interp && interp.result_kind === 'proposal_preview' && (() => {
                        const op = interp.operation
                        const outcome = proposalOutcomes[interp.proposal_id]
                        const hist = historicalProposalState[interp.proposal_id]
                        const alreadyApplied = isFixtureMode
                          ? fixtureSaved
                          : outcome?.status === 'applied' || hist?.status === 'applied'
                        const alreadyRejected =
                          outcome?.status === 'rejected' || hist?.status === 'rejected'
                        const alreadySuperseded = hist?.status === 'superseded'

                        return (
                          <div className="bw-voice-proposal-card bw-voice-proposal-card--inline">
                            <div className="bw-voice-proposal-meta">
                              <span className="bw-voice-proposal-badge">
                                {alreadyApplied
                                  ? 'Saved'
                                  : alreadyRejected
                                    ? 'Discarded'
                                    : alreadySuperseded
                                      ? 'Superseded'
                                      : getOperationBadgeLabel(op)}
                              </span>
                            </div>

                            <h2 className="bw-voice-proposal-title">{getPreviewTitle(op)}</h2>

                            {op.operation === 'create_activity' && (
                              <div className="bw-voice-proposal-grid">
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Date</span>
                                  <span className="bw-voice-val">
                                    {op.scheduled_date
                                      ? formatYmdDisplay(op.scheduled_date)
                                      : op.scheduled_start
                                        ? formatYmdDisplay(
                                            formatYmdInTimeZone(op.scheduled_start, timeZone)
                                          )
                                        : 'No date yet'}
                                  </span>
                                </div>
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Time</span>
                                  <span className="bw-voice-val">
                                    {op.scheduled_start
                                      ? formatTimeInTimeZone(op.scheduled_start, timeZone)
                                      : op.scheduled_date
                                        ? 'Time not set'
                                        : 'No date yet'}
                                  </span>
                                </div>
                                {op.duration_minutes ? (
                                  <div className="bw-voice-proposal-col">
                                    <span className="bw-voice-label">Duration</span>
                                    <span className="bw-voice-val">
                                      {op.duration_minutes} min
                                    </span>
                                  </div>
                                ) : null}
                                {op.location ? (
                                  <div className="bw-voice-proposal-col">
                                    <span className="bw-voice-label">Location</span>
                                    <span className="bw-voice-val">{op.location}</span>
                                  </div>
                                ) : null}
                              </div>
                            )}

                            {op.operation === 'update_activity' && (() => {
                              const summaryRows = buildCompactUpdateSummary(op, timeZone)
                              if (summaryRows.length === 0) return null
                              return (
                                <div className="bw-voice-diff-list">
                                  {summaryRows.map((row) => (
                                    <div key={row.label} className="bw-voice-diff-row">
                                      <span className="bw-voice-label">{row.label}</span>
                                      <span className="bw-voice-val">{row.value}</span>
                                    </div>
                                  ))}
                                </div>
                              )
                            })()}

                            {op.operation === 'cancel_activity' && (
                              <div className="bw-voice-proposal-grid">
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Action</span>
                                  <span className="bw-voice-val">
                                    {op.previous_status} → cancelled
                                  </span>
                                </div>
                                {op.reason ? (
                                  <div className="bw-voice-proposal-col">
                                    <span className="bw-voice-label">Reason</span>
                                    <span className="bw-voice-val">{op.reason}</span>
                                  </div>
                                ) : null}
                              </div>
                            )}

                            {op.operation === 'complete_activity' && (
                              <div className="bw-voice-proposal-grid">
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Action</span>
                                  <span className="bw-voice-val">
                                    {op.previous_status} → completed
                                  </span>
                                </div>
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Completed at</span>
                                  <span className="bw-voice-val">
                                    {formatTimeInTimeZone(op.completion_time, timeZone)}
                                  </span>
                                </div>
                              </div>
                            )}

                            {op.operation === 'reopen_activity' && (
                              <div className="bw-voice-proposal-grid">
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Action</span>
                                  <span className="bw-voice-val">
                                    {op.previous_status} → {op.target_status}
                                  </span>
                                </div>
                              </div>
                            )}

                            {op.operation === 'report_progress' && (
                              <div className="bw-voice-proposal-grid">
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Progress</span>
                                  <span className="bw-voice-val">
                                    +{op.amount} {op.unit} ({op.progress_kind})
                                  </span>
                                </div>
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">New totals</span>
                                  <span className="bw-voice-val">
                                    {op.new_total_duration} min · {op.new_total_count}x
                                  </span>
                                </div>
                              </div>
                            )}

                            {op.operation === 'correct_progress' && (
                              <div className="bw-voice-proposal-grid">
                                <div className="bw-voice-proposal-col">
                                  <span className="bw-voice-label">Correction</span>
                                  <span className="bw-voice-val">
                                    {op.original_amount} → {op.corrected_amount} {op.unit}
                                  </span>
                                </div>
                                {op.correction_reason ? (
                                  <div className="bw-voice-proposal-col">
                                    <span className="bw-voice-label">Reason</span>
                                    <span className="bw-voice-val">
                                      {op.correction_reason}
                                    </span>
                                  </div>
                                ) : null}
                              </div>
                            )}

                            {interp.environmental_review &&
                              interp.environmental_review.status !== 'not_needed' && (
                                <div
                                  className={`bw-env-review bw-env-review--${interp.environmental_review.advice_severity}`}
                                  role="region"
                                  aria-label="Environmental air quality review"
                                >
                                  <div className="bw-env-review-header">
                                    <span className="bw-env-review-badge">
                                      {interp.environmental_review.requires_explicit_review
                                        ? 'Review recommended'
                                        : 'Air quality check'}
                                    </span>
                                    <span className="bw-env-review-severity">
                                      Advice: {interp.environmental_review.advice_severity.replace(/_/g, ' ')}
                                    </span>
                                  </div>
                                  <p className="bw-env-review-rec">
                                    {interp.environmental_review.recommendation}
                                  </p>
                                  <div className="bw-env-review-metrics">
                                    {interp.environmental_review.aqi_value != null && (
                                      <span>
                                        AQI: {Math.round(interp.environmental_review.aqi_value)} (
                                        {interp.environmental_review.aqi_convention})
                                      </span>
                                    )}
                                    {interp.environmental_review.official_category && (
                                      <span>
                                        Official category:{' '}
                                        {interp.environmental_review.official_category.replace(/_/g, ' ')}
                                      </span>
                                    )}
                                    {interp.environmental_review.coverage && (
                                      <span>
                                        Coverage: {interp.environmental_review.coverage.replace(/_/g, ' ')}
                                      </span>
                                    )}
                                  </div>
                                  <details className="bw-env-review-details">
                                    <summary>Source &amp; freshness</summary>
                                    <div className="bw-env-review-details-body">
                                      <span>
                                        Retrieved:{' '}
                                        {new Date(interp.environmental_review.evaluated_at).toLocaleString()}
                                      </span>
                                      {interp.environmental_review.valid_until && (
                                        <span>
                                          Valid until:{' '}
                                          {new Date(interp.environmental_review.valid_until).toLocaleString()}
                                        </span>
                                      )}
                                      {interp.environmental_review.evidence_ids.length > 0 && (
                                        <span>
                                          Sources: {interp.environmental_review.evidence_ids.join(', ')}
                                        </span>
                                      )}
                                    </div>
                                  </details>
                                </div>
                              )}

                            {alreadyApplied ? (
                              <div className="bw-voice-confirmed-box">
                                <span>
                                  {op.operation === 'update_activity'
                                    ? 'Updated'
                                    : outcome?.message || 'Saved to your household schedule.'}
                                </span>
                                <button
                                  type="button"
                                  className="bw-voice-planner-link"
                                  onClick={() => onNavigate(getPlannerTargetRoute(op))}
                                >
                                  View schedule
                                </button>
                              </div>
                            ) : alreadyRejected || alreadySuperseded ? (
                              <div className="bw-voice-proposal-actions">
                                <span className="bw-voice-label">
                                  {outcome?.message || hist?.message}
                                </span>
                              </div>
                            ) : (
                              <div className="bw-voice-proposal-actions">
                                <button
                                  type="button"
                                  className="bw-voice-apply-btn"
                                  disabled={proposalActionBusy}
                                  onClick={() =>
                                    void handleConfirmProposal(
                                      interp.proposal_id,
                                      interp.workflow_revision,
                                      op
                                    )
                                  }
                                >
                                  {proposalActionBusy
                                    ? 'Saving...'
                                    : interp.environmental_review?.requires_explicit_review
                                      ? 'Keep original plan'
                                      : getConfirmActionLabel(op)}
                                </button>

                                {interp.environmental_review &&
                                  interp.environmental_review.status !== 'not_needed' && (
                                    <>
                                      <button
                                        type="button"
                                        className="bw-voice-secondary-btn"
                                        disabled={proposalActionBusy}
                                        onClick={() => {
                                          setTypedInput('Review an indoor option for this activity')
                                        }}
                                      >
                                        Review indoor option
                                      </button>
                                      <button
                                        type="button"
                                        className="bw-voice-secondary-btn"
                                        disabled={proposalActionBusy}
                                        onClick={() => {
                                          setTypedInput('Review another time for this activity')
                                        }}
                                      >
                                        Review another time
                                      </button>
                                    </>
                                  )}

                                {op.operation === 'create_activity' && (
                                  <button
                                    type="button"
                                    className="bw-voice-secondary-btn"
                                    disabled={proposalActionBusy}
                                    onClick={() => handleEditInPlanner(op)}
                                  >
                                    Edit in planner
                                  </button>
                                )}

                                <button
                                  type="button"
                                  className="bw-voice-discard-btn"
                                  disabled={proposalActionBusy}
                                  onClick={() =>
                                    void handleDiscardProposal(
                                      interp.proposal_id,
                                      interp.workflow_revision,
                                      item.id
                                    )
                                  }
                                >
                                  Discard
                                </button>
                              </div>
                            )}
                          </div>
                        )
                      })()}

                      {showInline && interp && interp.result_kind === 'environmental_read' && (
                        <div
                          className="bw-env-review"
                          role="region"
                          aria-label="Read-only environmental guidance"
                        >
                          <div className="bw-env-review-header">
                            <span className="bw-env-review-badge">
                              Environmental info ({interp.question_kind.replace(/_/g, ' ')})
                            </span>
                            {interp.aqi_convention && (
                              <span className="bw-env-review-severity">
                                {interp.aqi_convention}
                              </span>
                            )}
                          </div>
                          {interp.weather_summary && (
                            <p className="bw-env-review-rec">{interp.weather_summary}</p>
                          )}
                          {interp.aqi_summary && (
                            <p className="bw-env-review-rec">{interp.aqi_summary}</p>
                          )}
                          {interp.home_guidance.length > 0 && (
                            <ul className="bw-env-review-details-body">
                              {interp.home_guidance.map((tip, idx) => (
                                <li key={idx}>{tip}</li>
                              ))}
                            </ul>
                          )}
                          {interp.limitations.length > 0 && (
                            <p className="bw-env-review-severity">
                              {interp.limitations.join(' ')}
                            </p>
                          )}
                        </div>
                      )}

                      {showInline && interp && interp.result_kind === 'query_result' && (() => {
                        const qr = interp as AssistantQueryResponse
                        if (qr.matching_activities.length === 0) return null
                        return (
                          <div className="bw-voice-proposal-card bw-voice-proposal-card--inline">
                            <div className="bw-voice-proposal-meta">
                              <span className="bw-voice-proposal-badge">
                                Schedule ({qr.total_matches})
                              </span>
                            </div>
                            <div className="bw-voice-diff-list">
                              {qr.matching_activities.slice(0, 6).map((m) => (
                                <div key={m.id} className="bw-voice-diff-row">
                                  <span className="bw-voice-val">{m.title}</span>
                                  <span className="bw-voice-label">
                                    {m.scheduled_start
                                      ? `${formatYmdDisplay(formatYmdInTimeZone(m.scheduled_start, timeZone))} · ${formatTimeInTimeZone(m.scheduled_start, timeZone)}`
                                      : m.scheduled_date
                                        ? `${formatYmdDisplay(m.scheduled_date)} · Time not set`
                                        : 'No date yet'}
                                    {m.status !== 'planned' ? ` · ${m.status}` : ''}
                                  </span>
                                </div>
                              ))}
                            </div>
                            <div className="bw-voice-proposal-actions">
                              <button
                                type="button"
                                className="bw-voice-secondary-btn"
                                onClick={() => onNavigate('/planner')}
                              >
                                Open Schedule
                              </button>
                            </div>
                          </div>
                        )
                      })()}

                      {showInline && interp && interp.result_kind === 'clarify' && (() => {
                        const clar = interp as AssistantClarifyResponse
                        if (clar.candidate_activities.length === 0) return null
                        return (
                          <div className="bw-voice-proposal-card bw-voice-proposal-card--inline">
                            <div className="bw-voice-proposal-actions">
                              {clar.candidate_activities.slice(0, 4).map((cand) => (
                                <button
                                  key={cand.id}
                                  type="button"
                                  className="bw-voice-secondary-btn"
                                  onClick={() =>
                                    void coordinator.submitTypedTurn(cand.title)
                                  }
                                >
                                  {cand.title}
                                </button>
                              ))}
                            </div>
                          </div>
                        )
                      })()}
                    </div>
                  )
                })
              ) : (
                <div className="bw-assistant-starters" aria-label="Example requests">
                  {STARTER_PROMPTS.map((sample) => (
                    <button
                      key={sample}
                      type="button"
                      className="bw-assistant-starter-chip"
                      onClick={() => void submitMessage(sample)}
                    >
                      {sample}
                    </button>
                  ))}
                </div>
              )}
              <div ref={threadEndRef} />
              </section>
              {hasNewMessages && (
                <button
                  type="button"
                  className="bw-assistant-new-msg-btn"
                  onClick={scrollToBottom}
                >
                  New messages ↓
                </button>
              )}
            </div>

            <div className="bw-assistant-footer">

            {/* Error & Recovery Strip */}
            {activeErrorText && (
              <div className="bw-assistant-toast is-error" role="alert">
                {activeErrorText}
              </div>
            )}

            {(coordinator.pendingRecovery ||
              coordinator.state === 'recovering' ||
              coordinator.speechError) &&
              !isFixtureMode && (
                <div className="bw-assistant-recovery-row">
                  {coordinator.pendingRecovery && (
                    <button
                      type="button"
                      className="bw-voice-apply-btn"
                      onClick={() => void coordinator.retryPendingTurn()}
                    >
                      Retry turn
                    </button>
                  )}
                  <button
                    type="button"
                    className="bw-voice-secondary-btn"
                    onClick={() => void coordinator.reconcileSession()}
                  >
                    Reconcile
                  </button>
                  {coordinator.speechError && (
                    <button
                      type="button"
                      className="bw-voice-secondary-btn"
                      onClick={() => void coordinator.retrySpeechPlayback()}
                    >
                      Replay voice
                    </button>
                  )}
                </div>
              )}

            {/* Inline Keyboard Composer (within same centered column) */}
            {composerOpen && (
              <form
                className="bw-keyboard-inline-form"
                onSubmit={handleSendTyped}
                aria-label="Send message to assistant"
              >
                <textarea
                  ref={typedInputRef}
                  rows={2}
                  className="bw-keyboard-input"
                  value={typedInput}
                  onChange={(e) => setTypedInput(e.target.value)}
                  onKeyDown={handleComposerKeyDown}
                  placeholder='Try "Add yoga tomorrow at 7 AM" or "yes"'
                  disabled={submittingTyped}
                  aria-label="Message for AI Assistant"
                />
                <div className="bw-keyboard-footer">
                  <span className="bw-keyboard-count">
                    Enter to send · Shift+Enter for new line
                  </span>
                  <div className="bw-keyboard-actions">
                    <button
                      type="button"
                      className="bw-voice-discard-btn"
                      onClick={() => setComposerOpen(false)}
                    >
                      Close
                    </button>
                    <button
                      type="submit"
                      className="bw-keyboard-submit"
                      disabled={submittingTyped || !typedInput.trim()}
                    >
                      {submittingTyped ? 'Sending...' : 'Send'}
                    </button>
                  </div>
                </div>
              </form>
            )}

            {/* Controls Dock (20-24px below dialogue/composer) */}
            <div className="bw-assistant-controls-row">
              <button
                type="button"
                className={`bw-assistant-pill-btn ${composerOpen ? 'is-active' : ''}`}
                onClick={() => setComposerOpen((prev) => !prev)}
                aria-expanded={composerOpen}
              >
                <svg
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  aria-hidden="true"
                >
                  <rect x="2" y="5" width="20" height="14" rx="2" />
                  <path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M8 13h8" />
                </svg>
                <span>{composerOpen ? 'Hide typing' : 'Type instead'}</span>
              </button>

              <button
                type="button"
                className={`bw-assistant-mute-btn ${isMicPaused ? 'is-muted' : ''}`}
                onClick={() => void handleMicToggle()}
                aria-label={
                  isMicPaused
                    ? 'Start or resume microphone'
                    : 'Pause microphone'
                }
                title={
                  isMicPaused
                    ? 'Start or resume microphone'
                    : 'Pause microphone'
                }
              >
                {isMicPaused ? (
                  <svg
                    width="22"
                    height="22"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    aria-hidden="true"
                  >
                    <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
                    <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                    <line x1="12" y1="19" x2="12" y2="23" />
                    <line x1="8" y1="23" x2="16" y2="23" />
                  </svg>
                ) : (
                  <svg
                    width="22"
                    height="22"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    aria-hidden="true"
                  >
                    <rect x="7" y="7" width="10" height="10" rx="2" />
                  </svg>
                )}
              </button>

              <button
                type="button"
                className={`bw-assistant-pill-btn ${
                  coordinator.isSpeakerMuted ? 'is-muted' : ''
                }`}
                onClick={() => coordinator.toggleSpeakerMute()}
                aria-pressed={coordinator.isSpeakerMuted}
              >
                {coordinator.isSpeakerMuted ? (
                  <>
                    <svg
                      width="16"
                      height="16"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      aria-hidden="true"
                    >
                      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
                      <line x1="23" y1="9" x2="17" y2="15" />
                      <line x1="17" y1="9" x2="23" y2="15" />
                    </svg>
                    <span>Voice muted</span>
                  </>
                ) : (
                  <>
                    <svg
                      width="16"
                      height="16"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      aria-hidden="true"
                    >
                      <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
                      <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
                    </svg>
                    <span>Voice on</span>
                  </>
                )}
              </button>

              {(coordinator.speechState === 'playing' ||
                coordinator.speechState === 'generating') && (
                <button
                  type="button"
                  className="bw-voice-secondary-btn"
                  onClick={() => coordinator.stopSpeaking()}
                >
                  Stop audio
                </button>
              )}

              {isSessionRunning && (
                <button
                  type="button"
                  className="bw-voice-discard-btn"
                  onClick={() => void coordinator.endConversation()}
                >
                  End session
                </button>
              )}
            </div>

            {dialogueItems.length === 0 && !tipDismissed && (
              <div className="bw-assistant-headphone-tip">
                <span>Headphones help avoid echo during hands-free turns.</span>
                <button
                  type="button"
                  className="bw-tip-dismiss-btn"
                  onClick={() => setTipDismissed(true)}
                  aria-label="Dismiss headphone tip"
                >
                  Dismiss
                </button>
              </div>
            )}
            </div>
          </div>
        </main>
      </div>

      {/* Navigation Drawer (overlays cleanly without shifting assistant centering) */}
      <DualRailSidebar
        household={household}
        availableHouseholds={availableHouseholds}
        onSelectHousehold={onSelectHousehold}
        currentUser={currentUser}
        activeNav="assistant"
        onNavigate={(route) => {
          setDrawerOpen(false)
          onNavigate(route)
        }}
        onSignOut={() => {
          setDrawerOpen(false)
          onSignOut?.()
        }}
        isDrawerOnly
        isOpen={drawerOpen}
        onClose={() => {
          setDrawerOpen(false)
          requestAnimationFrame(() => menuToggleRef.current?.focus())
        }}
      />
    </div>
  )
}
