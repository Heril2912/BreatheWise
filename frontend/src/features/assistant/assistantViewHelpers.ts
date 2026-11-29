import type {
  AssistantInterpretationResponse,
  ValidatedPreviewOperation,
} from '../../api/assistant'
import {
  formatTimeInTimeZone,
  formatYmdDisplay,
  formatYmdInTimeZone,
  getHhMmInTimeZone,
} from '../../shared/dateTime'
import type { ActivityFormPrefill } from '../planner/ActivityFormModal'
import type { CoordinatorState } from '../planner/voice/useConversationCoordinator'

export const FIXTURE_PREVIEW: AssistantInterpretationResponse = {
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

export const STARTER_PROMPTS = [
  'Schedule yoga tomorrow at 7 AM',
  "What's on our schedule today?",
  'Move evening walk to 6 PM',
]

export interface CompactSummaryRow {
  label: string
  value: string
}

export function getPreviewTitle(op: ValidatedPreviewOperation): string {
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

export function getOperationBadgeLabel(op: ValidatedPreviewOperation): string {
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

export function getConfirmActionLabel(op: ValidatedPreviewOperation): string {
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

export function buildCompactUpdateSummary(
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

export function getTruthfulStatusLabel(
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

export function buildCreatePrefill(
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
    subjectType: op.subject_type,
    subjectChildId: op.subject_child_id || undefined,
  }
}

export function getPlannerTargetRouteForOp(
  op: ValidatedPreviewOperation,
  timeZone: string
): string {
  if (op.operation === 'create_activity') {
    if (op.scheduled_start) {
      return `/planner?date=${encodeURIComponent(formatYmdInTimeZone(op.scheduled_start, timeZone))}`
    }
    if (op.scheduled_date) {
      return `/planner?date=${encodeURIComponent(op.scheduled_date)}`
    }
    return '/planner?view=no_date_yet'
  }
  if (op.operation === 'update_activity') {
    const startRaw =
      typeof op.proposed_changes.scheduled_start === 'string'
        ? op.proposed_changes.scheduled_start
        : typeof op.before_state.scheduled_start === 'string'
          ? op.before_state.scheduled_start
          : null
    if (startRaw) {
      return `/planner?date=${encodeURIComponent(formatYmdInTimeZone(startRaw, timeZone))}`
    }
    const dateRaw =
      typeof op.proposed_changes.scheduled_date === 'string'
        ? op.proposed_changes.scheduled_date
        : typeof op.before_state.scheduled_date === 'string'
          ? op.before_state.scheduled_date
          : null
    if (dateRaw) {
      return `/planner?date=${encodeURIComponent(dateRaw)}`
    }
  }
  return '/planner'
}
