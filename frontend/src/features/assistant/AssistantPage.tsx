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
  type AssistantProposeResponse,
  type EnvironmentalEvaluationResult,
  type ValidatedPreviewOperation,
} from '../../api/assistant'
import { ApiError } from '../../api/client'
import { isAssistantMocked, isVoiceEnabled } from '../../shared/featureFlags'
import { PLANNER_DRAFT_STORAGE_KEY } from '../planner/PlannerPage'
import { SpeakingOrb, type SpeakingOrbState } from '../../components/SpeakingOrb'
import {
  DualRailSidebar,
  type SidebarHouseholdContext,
  type SidebarUserContext,
} from '../navigation/DualRailSidebar'
import {
  useConversationCoordinator,
} from '../planner/voice/useConversationCoordinator'
import {
  FIXTURE_PREVIEW,
  STARTER_PROMPTS,
  buildCreatePrefill,
  getPreviewTitle,
  getTruthfulStatusLabel,
} from './assistantViewHelpers'
import { AssistantInlineCards } from './AssistantInlineCards'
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
  const isEnvFixture =
    typeof window !== 'undefined' &&
    new URLSearchParams(window.location.search).get('envFixture') === '1'
  const isFixtureMode = isFixture || isEnvFixture || isAssistantMocked()
  const voiceEnabled = isVoiceEnabled()
  const timeZone = household.timezone || 'UTC'

  const coordinator = useConversationCoordinator({
    householdId: household.id,
    userId: currentUser.id,
    householdTimezone: timeZone,
    voiceEnabled,
    onActivityApplied,
  })
  const { startConversation, acquireSuspension, releaseSuspension } = coordinator

  useEffect(() => {
    document.title = 'Assistant · BreatheWise'
  }, [])

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [composerOpen, setComposerOpen] = useState(!voiceEnabled)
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

  // Auto-start only if voice is enabled and mic permission is already granted (no unsolicited permission popup)
  useEffect(() => {
    if (!voiceEnabled || isFixtureMode) return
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
  }, [household.id, isFixtureMode, startConversation, voiceEnabled])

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
    if (isEnvFixture) {
      const nowIso = '2026-11-29T06:00:00Z'
      const validIso = '2026-11-29T07:00:00Z'
      const makeScenario = (
        id: string,
        title: string,
        msg: string,
        envReview: EnvironmentalEvaluationResult
      ) => ({
        id,
        role: 'assistant' as const,
        text: msg,
        interpretationResult: {
          result_kind: 'proposal_preview' as const,
          workflow_id: `wf-${id}`,
          workflow_revision: 1,
          proposal_id: `prop-${id}`,
          household_id: household.id,
          actor_user_id: 'fixture-user',
          status: 'pending_review' as const,
          review_required: true as const,
          operation: {
            operation: 'create_activity' as const,
            title,
            subject_type: 'adult' as const,
            schedule_type: 'exact_time' as const,
            scheduled_date: null,
            scheduled_start: '2026-11-29T08:00:00Z',
            duration_minutes: 45,
            location: 'Local Park',
            evidence: [{ quote: title }],
          },
          expires_at: validIso,
          assistant_message: msg,
          environmental_review: envReview,
        } satisfies AssistantProposeResponse,
        resultKind: 'proposal_preview',
        proposalId: `prop-${id}`,
        workflowRevision: 1,
      })

      return [
        makeScenario(
          'env-high',
          'Scenario A: High-Concern Outdoor Walk',
          'Outdoor walk is ready for review. Air quality is unhealthy; explicit review is required before saving.',
          {
            status: 'evaluated',
            policy_version: '2026-11-28.us-epa.v1',
            aqi_convention: 'US_EPA',
            official_category: 'unhealthy',
            advice_severity: 'high',
            requires_explicit_review: true,
            aqi_value: 165,
            time_precision: 'known_interval',
            coverage: 'complete',
            evidence_ids: ['epa-aqi-basics-2024', 'open-meteo-cams-2026'],
            recommendation:
              'Unhealthy air quality (US EPA AQI 165). Consider an indoor option or another time, or keep the original plan.',
            evaluated_at: nowIso,
            valid_until: validIso,
          }
        ),
        makeScenario(
          'env-low',
          'Scenario B: Lower-Concern Outdoor Walk',
          'Outdoor walk is ready for review. Forecast air quality is good.',
          {
            status: 'evaluated',
            policy_version: '2026-11-28.us-epa.v1',
            aqi_convention: 'US_EPA',
            official_category: 'good',
            advice_severity: 'none',
            requires_explicit_review: false,
            aqi_value: 38,
            time_precision: 'known_interval',
            coverage: 'complete',
            evidence_ids: ['epa-aqi-basics-2024', 'open-meteo-cams-2026'],
            recommendation: 'Good air quality (US EPA AQI 38) for the planned outdoor window.',
            evaluated_at: nowIso,
            valid_until: validIso,
          }
        ),
        makeScenario(
          'env-unavailable',
          'Scenario C: Unavailable Forecast Walk',
          'Outdoor walk is ready for manual review; air-quality forecast is currently unavailable.',
          {
            status: 'invalid_or_missing_data',
            policy_version: '2026-11-28.us-epa.v1',
            aqi_convention: 'US_EPA',
            official_category: null,
            advice_severity: 'none',
            requires_explicit_review: false,
            aqi_value: null,
            time_precision: 'known_interval',
            coverage: 'unavailable',
            evidence_ids: [],
            recommendation:
              'Air-quality check unavailable. Manual review is preserved without an air-quality verdict.',
            evaluated_at: nowIso,
            valid_until: null,
          }
        ),
      ]
    }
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
  }, [isEnvFixture, household.id, isFixtureMode, fixtureMessages, fixtureDraft, coordinator.messages])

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
        <a href="#bw-assistant-stage" className="bw-skip-link">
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

                      {showInline && interp && (
                        <AssistantInlineCards
                          itemId={item.id}
                          interpretation={interp}
                          timeZone={timeZone}
                          isFixtureMode={isFixtureMode}
                          isEnvFixture={isEnvFixture}
                          fixtureSaved={fixtureSaved}
                          proposalActionBusy={proposalActionBusy}
                          proposalOutcomes={proposalOutcomes}
                          historicalProposalState={historicalProposalState}
                          onConfirmProposal={handleConfirmProposal}
                          onDiscardProposal={handleDiscardProposal}
                          onPrefillFollowUp={setTypedInput}
                          onEditInPlanner={handleEditInPlanner}
                          onSubmitClarificationChoice={(title) =>
                            coordinator.submitTypedTurn(title)
                          }
                          onNavigate={onNavigate}
                        />
                      )}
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
                  {voiceEnabled && coordinator.speechError && (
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

              {voiceEnabled && (
                <>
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
                </>
              )}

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
