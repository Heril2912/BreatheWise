/**
 * BreatheWise Assistant & Activity API Contracts (Phase 2C.3)
 *
 * Implements strict TypeScript types matching the backend contracts:
 * - /api/v1/households/{household_id}/assistant/interpret
 * - /api/v1/households/{household_id}/assistant/workflows/{workflow_id}
 * - /api/v1/households/{household_id}/assistant/clarifications/reply
 * - /api/v1/households/{household_id}/assistant/proposals/{proposal_id}/apply
 * - /api/v1/households/{household_id}/assistant/proposals/{proposal_id}/reject
 * - /api/v1/households/{household_id}/activities
 */

import { apiClient } from './client'

export type ActivityStatus = 'planned' | 'in_progress' | 'completed' | 'cancelled'
export type SubjectType = 'adult' | 'child'
export type SupportedOperation = 'create_activity' | 'update_activity' | 'query_activities'
export type ScheduleType = 'unscheduled' | 'date_only' | 'exact_time'

export interface UnresolvedConstraint {
  constraint_type: string
  raw_expression: string
  reason: string
}

export interface InterpretationEvidence {
  turn_id?: string
  quote: string
}

export type ProgressKind = 'duration' | 'count'
export type ProgressUnit = 'minutes' | 'hours' | 'repetitions' | 'steps' | 'km' | 'meters' | 'sessions'
export type ProgressStatus = 'active' | 'corrected'

export interface ReportProgressPreview {
  operation: 'report_progress'
  target_activity_id: string
  target_version: number
  activity_title: string
  progress_kind: ProgressKind
  amount: number
  unit: ProgressUnit
  occurrence_time: string
  note?: string | null
  current_total_duration: number
  current_total_count: number
  new_total_duration: number
  new_total_count: number
  evidence: InterpretationEvidence[]
  raw_time_expression?: string | null
}

export interface CorrectProgressPreview {
  operation: 'correct_progress'
  target_activity_id: string
  target_version: number
  target_report_id: string
  report_expected_version: number
  activity_title: string
  progress_kind: ProgressKind
  original_amount: number
  corrected_amount: number
  unit: ProgressUnit
  occurrence_time: string
  correction_reason?: string | null
  new_total_duration: number
  new_total_count: number
  evidence: InterpretationEvidence[]
  raw_time_expression?: string | null
}

export interface CompleteActivityPreview {
  operation: 'complete_activity'
  target_activity_id: string
  target_version: number
  activity_title: string
  completion_time: string
  previous_status: ActivityStatus
  evidence: InterpretationEvidence[]
  raw_time_expression?: string | null
}

export interface ReopenActivityPreview {
  operation: 'reopen_activity'
  target_activity_id: string
  target_version: number
  activity_title: string
  target_status: ActivityStatus
  previous_status: ActivityStatus
  evidence: InterpretationEvidence[]
  raw_time_expression?: string | null
}

export interface CreateActivityPreview {
  operation: 'create_activity'
  title: string
  description?: string | null
  location?: string | null
  subject_type: SubjectType
  subject_user_id?: string | null
  subject_child_id?: string | null
  schedule_type?: ScheduleType | null
  scheduled_date?: string | null // YYYY-MM-DD
  scheduled_start?: string | null // ISO 8601
  scheduled_end?: string | null // ISO 8601
  duration_minutes?: number | null
  unresolved_constraints?: UnresolvedConstraint[]
  raw_time_expression?: string | null
  evidence: InterpretationEvidence[]
}

export interface UpdateActivityPreview {
  operation: 'update_activity'
  target_activity_id: string
  target_version: number
  before_state: Record<string, unknown>
  proposed_changes: Record<string, unknown>
  clear_fields: string[]
  schedule_type?: ScheduleType | null
  duration_minutes?: number | null
  unresolved_constraints?: UnresolvedConstraint[]
  raw_time_expression?: string | null
  evidence: InterpretationEvidence[]
}

export interface CancelActivityPreview {
  operation: 'cancel_activity'
  target_activity_id: string
  target_version: number
  activity_title: string
  previous_status: ActivityStatus
  reason?: string | null
  evidence: InterpretationEvidence[]
  raw_time_expression?: string | null
}

export type ValidatedPreviewOperation =
  | CreateActivityPreview
  | UpdateActivityPreview
  | CancelActivityPreview
  | ReportProgressPreview
  | CorrectProgressPreview
  | CompleteActivityPreview
  | ReopenActivityPreview

export interface CandidateActivitySummary {
  id: string
  title: string
  status: ActivityStatus
  scheduled_date?: string | null
  scheduled_start?: string | null
  subject_type: SubjectType
}

export interface SpeechMetadata {
  text: string
  voice: string
  speed: number
  response_kind: string
  reference_id?: string | null
}

export type UsAqiCategory =
  | 'good'
  | 'moderate'
  | 'unhealthy_for_sensitive_groups'
  | 'unhealthy'
  | 'very_unhealthy'
  | 'hazardous'

export type AdviceSeverity = 'none' | 'low' | 'moderate' | 'high' | 'very_high'

export type EvaluationStatus =
  | 'evaluated'
  | 'partial'
  | 'not_needed'
  | 'stale'
  | 'unsupported_convention'
  | 'invalid_or_missing_data'
  | 'insufficient_context'

export interface EnvironmentalEvaluationResult {
  status: EvaluationStatus
  policy_version: string
  aqi_convention: string
  official_category?: UsAqiCategory | null
  advice_severity: AdviceSeverity
  requires_explicit_review: boolean
  aqi_value?: number | null
  time_precision?: string | null
  coverage?: string | null
  evidence_ids: string[]
  recommendation: string
  evaluated_at: string
  valid_until?: string | null
  request_id?: string | null
  provider_name?: string | null
  data_kind?: string | null
  sample_valid_time?: string | null
  sample_offset_minutes?: number | null
  location_label?: string | null
  location_source?: string | null
  requested_lat?: number | null
  requested_lon?: number | null
  grid_lat?: number | null
  grid_lon?: number | null
}

export interface AssistantProposeResponse {
  result_kind: 'proposal_preview'
  workflow_id: string
  workflow_revision: number
  proposal_id: string
  household_id: string
  actor_user_id: string
  status: 'pending_review'
  review_required: true
  operation: ValidatedPreviewOperation
  expires_at: string
  assistant_message?: string | null
  notice?: string
  environmental_review?: EnvironmentalEvaluationResult | null
  speech?: SpeechMetadata | null
}

export interface AssistantClarifyResponse {
  result_kind: 'clarify'
  workflow_id: string
  workflow_revision: number
  clarification_id: string
  turn_number: number
  question: string
  candidate_activities: CandidateActivitySummary[]
  expires_at?: string | null
  assistant_message?: string | null
  speech?: SpeechMetadata | null
}

export interface ActivityQueryMatch {
  id: string
  title: string
  status: ActivityStatus
  scheduled_date?: string | null
  scheduled_start?: string | null
  scheduled_end?: string | null
  location?: string | null
  subject_type: SubjectType
}

export interface AssistantQueryResponse {
  result_kind: 'query_result'
  query_text?: string | null
  matching_activities: ActivityQueryMatch[]
  total_matches: number
  is_truncated: boolean
  notice?: string | null
  assistant_message?: string | null
  speech?: SpeechMetadata | null
}

export interface AssistantNoActionResponse {
  result_kind: 'no_action'
  reason: string
  preserved_intent?: string | null
  assistant_message?: string | null
  speech?: SpeechMetadata | null
}

export interface AssistantErrorResponse {
  result_kind: 'error'
  error_code: string
  message: string
  speech?: SpeechMetadata | null
}

export type EnvironmentalQuestionKind =
  | 'weather'
  | 'aqi'
  | 'suitability'
  | 'home_guidance'
  | 'combined'

export interface AssistantEnvironmentalReadResponse {
  result_kind: 'environmental_read'
  question_kind: EnvironmentalQuestionKind
  location_label?: string | null
  period_label?: string | null
  weather_summary?: string | null
  weather_available: boolean
  aqi_summary?: string | null
  aqi_available: boolean
  aqi_convention?: string | null
  official_category?: string | null
  advice_severity?: string | null
  home_guidance: string[]
  evidence_ids: string[]
  limitations: string[]
  assistant_message: string
  notice: string
  speech?: SpeechMetadata | null
}

export type AssistantInterpretationResponse =
  | AssistantProposeResponse
  | AssistantClarifyResponse
  | AssistantQueryResponse
  | AssistantEnvironmentalReadResponse
  | AssistantNoActionResponse
  | AssistantErrorResponse

export interface ProposalApplyResponse {
  result_kind: 'proposal_applied'
  proposal_id: string
  workflow_id: string
  activity_id: string
  is_replayed: boolean
  applied_at: string
  message: string
  speech?: SpeechMetadata | null
}

export interface ProposalRejectResponse {
  result_kind: 'proposal_rejected'
  proposal_id: string
  workflow_id: string
  rejected_at: string
  message: string
  speech?: SpeechMetadata | null
}

export interface SavedActivity {
  id: string
  household_id: string
  creator_user_id: string
  subject_type: SubjectType
  subject_user_id?: string | null
  subject_child_id?: string | null
  title: string
  description?: string | null
  location?: string | null
  status: ActivityStatus
  scheduled_date?: string | null
  scheduled_start?: string | null
  scheduled_end?: string | null
  version: number
  completed_at?: string | null
  purge_eligible_at?: string | null
  created_at: string
  updated_at: string
}

export interface ListActivitiesResponse {
  activities: SavedActivity[]
  total_count: number
  limit: number
  offset: number
}

// ----------------------------------------------------------------------------
// API Client Functions with Assistant Timeout (30s max for AI interpretation)
// ----------------------------------------------------------------------------

const ASSISTANT_TIMEOUT_MS = 30000

export async function interpretText(
  householdId: string,
  payload: { text: string; timezone: string; submission_key?: string },
  signal?: AbortSignal
): Promise<AssistantInterpretationResponse> {
  return apiClient<AssistantInterpretationResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/interpret`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: ASSISTANT_TIMEOUT_MS,
      signal,
    }
  )
}

export async function getWorkflow(
  householdId: string,
  workflowId: string,
  signal?: AbortSignal
): Promise<AssistantInterpretationResponse> {
  return apiClient<AssistantInterpretationResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/workflows/${encodeURIComponent(workflowId)}`,
    {
      method: 'GET',
      signal,
    }
  )
}

export async function replyToClarification(
  householdId: string,
  payload: {
    workflow_id: string
    expected_revision: number
    clarification_id: string
    reply_text: string
  },
  signal?: AbortSignal
): Promise<AssistantInterpretationResponse> {
  return apiClient<AssistantInterpretationResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/clarifications/reply`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: ASSISTANT_TIMEOUT_MS,
      signal,
    }
  )
}

export async function applyProposal(
  householdId: string,
  proposalId: string,
  expectedRevision: number,
  signal?: AbortSignal
): Promise<ProposalApplyResponse> {
  return apiClient<ProposalApplyResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/proposals/${encodeURIComponent(proposalId)}/apply`,
    {
      method: 'POST',
      body: JSON.stringify({ expected_revision: expectedRevision }),
      signal,
    }
  )
}

export async function rejectProposal(
  householdId: string,
  proposalId: string,
  expectedRevision: number,
  reason?: string,
  signal?: AbortSignal
): Promise<ProposalRejectResponse> {
  return apiClient<ProposalRejectResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/proposals/${encodeURIComponent(proposalId)}/reject`,
    {
      method: 'POST',
      body: JSON.stringify({ expected_revision: expectedRevision, reason }),
      signal,
    }
  )
}

export async function listHouseholdActivities(
  householdId: string,
  includeArchived: boolean = false,
  signal?: AbortSignal
): Promise<ListActivitiesResponse> {
  const query = includeArchived ? '?limit=50&include_archived=true' : '?limit=50'
  return apiClient<ListActivitiesResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities${query}`,
    {
      method: 'GET',
      signal,
    }
  )
}

export async function reopenActivity(
  householdId: string,
  activityId: string,
  expectedVersion: number,
  targetStatus: 'planned' | 'in_progress' = 'in_progress',
  reason?: string,
  signal?: AbortSignal
): Promise<SavedActivity> {
  return apiClient<SavedActivity>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/${encodeURIComponent(activityId)}/reopen`,
    {
      method: 'POST',
      body: JSON.stringify({
        expected_version: expectedVersion,
        target_status: targetStatus,
        reason,
      }),
      signal,
    }
  )
}

export async function manualCreateActivity(
  householdId: string,
  payload: {
    title: string
    description?: string | null
    location?: string | null
    subject_type?: SubjectType
    subject_child_id?: string | null
    scheduled_date?: string | null
    scheduled_start?: string | null
    scheduled_end?: string | null
  },
  signal?: AbortSignal
): Promise<SavedActivity> {
  return apiClient<SavedActivity>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

// -----------------------------------------------------------------------------
// Phase 3B Conversation & Focus API Contracts
// -----------------------------------------------------------------------------

export interface ActivityFocusSummary {
  activity_id: string
  title: string
  focus_source: 'applied_activity' | 'explicit_selection' | 'resolved_target'
  observed_version: number
  scheduled_date?: string | null
  scheduled_start?: string | null
  subject_type: SubjectType
  created_at: string
  expires_at: string
}

export interface ConversationTurnOut {
  turn_id: string
  sequence_number: number
  role: string
  content: string
  workflow_id?: string | null
  created_at: string
}

export interface ConversationStateOut {
  conversation_id: string
  household_id: string
  actor_user_id: string
  status: string
  revision: number
  timezone: string
  active_workflow_id?: string | null
  current_focus?: ActivityFocusSummary | null
  recent_turns: ConversationTurnOut[]
  expires_at: string
  created_at: string
  updated_at: string
}

export interface ConversationResetResponse {
  result_kind: 'conversation_reset'
  conversation_id: string
  revision: number
  message: string
}

export async function getCurrentConversation(
  householdId: string,
  signal?: AbortSignal
): Promise<ConversationStateOut> {
  return apiClient<ConversationStateOut>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/current`,
    {
      method: 'GET',
      signal,
    }
  )
}

export async function resetConversation(
  householdId: string,
  conversationId: string,
  expectedRevision: number,
  reason?: string,
  signal?: AbortSignal
): Promise<ConversationResetResponse> {
  return apiClient<ConversationResetResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/${encodeURIComponent(conversationId)}/reset`,
    {
      method: 'POST',
      body: JSON.stringify({ expected_revision: expectedRevision, reason }),
      signal,
    }
  )
}

export interface ProgressReportResponse {
  id: string
  activity_id: string
  household_id: string
  actor_user_id: string
  progress_kind: ProgressKind
  amount: number
  unit: ProgressUnit
  occurrence_time: string
  note?: string | null
  status: ProgressStatus
  version: number
  correction_of_id?: string | null
  corrected_by_id?: string | null
  created_at: string
  updated_at: string
}

export interface ProgressSummary {
  activity_id: string
  total_duration_minutes: number
  total_count: number
  count_unit?: string | null
  active_reports_count: number
  is_completed: boolean
  completed_at?: string | null
}

export interface ProgressListResponse {
  activity_id: string
  summary: ProgressSummary
  reports: ProgressReportResponse[]
  total_count: number
}

export async function getActivityProgress(
  householdId: string,
  activityId: string,
  signal?: AbortSignal
): Promise<ProgressListResponse> {
  return apiClient<ProgressListResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/${encodeURIComponent(activityId)}/progress`,
    {
      method: 'GET',
      signal,
    }
  )
}

export async function manualReportProgress(
  householdId: string,
  activityId: string,
  payload: {
    progress_kind: ProgressKind
    amount: number
    unit: ProgressUnit
    occurrence_time?: string | null
    note?: string | null
  },
  signal?: AbortSignal
): Promise<ProgressReportResponse> {
  return apiClient<ProgressReportResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/${encodeURIComponent(activityId)}/progress`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function manualCompleteActivity(
  householdId: string,
  activityId: string,
  expectedVersion: number,
  completionTime?: string,
  signal?: AbortSignal
): Promise<SavedActivity> {
  return apiClient<SavedActivity>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/${encodeURIComponent(activityId)}/complete`,
    {
      method: 'POST',
      body: JSON.stringify({ expected_version: expectedVersion, completion_time: completionTime }),
      signal,
    }
  )
}

export async function manualReopenActivity(
  householdId: string,
  activityId: string,
  expectedVersion: number,
  targetStatus: ActivityStatus = 'planned',
  signal?: AbortSignal
): Promise<SavedActivity> {
  return apiClient<SavedActivity>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/${encodeURIComponent(activityId)}/reopen`,
    {
      method: 'POST',
      body: JSON.stringify({ expected_version: expectedVersion, target_status: targetStatus }),
      signal,
    }
  )
}

// ---------------------------------------------------------------------------
// Voice & Speech Transcription Contracts (Phase 4A.2 & 4A.3)
// ---------------------------------------------------------------------------

export type TranscriptionOutcome = 'success' | 'no_speech'

export interface AudioSegmentDiagnostic {
  start_second?: number | null
  end_second?: number | null
  text?: string | null
}

export interface TranscriptResult {
  request_id: string
  text: string
  outcome: TranscriptionOutcome
  language: string
  audio_duration_seconds: number
  segments?: AudioSegmentDiagnostic[] | null
}

export const TRANSCRIPTION_TIMEOUT_MS = 25000 // 25s timeout for audio conversion + STT

export async function transcribeAudio(
  householdId: string,
  audioBlob: Blob,
  filename = 'recording.webm',
  signal?: AbortSignal
): Promise<TranscriptResult> {
  const formData = new FormData()
  formData.append('file', audioBlob, filename)

  return apiClient<TranscriptResult>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/transcribe`,
    {
      method: 'POST',
      body: formData,
      timeoutMs: TRANSCRIPTION_TIMEOUT_MS,
      signal,
    }
  )
}

// ---------------------------------------------------------------------------
// Text-to-Speech (Kokoro) Synthesis Contracts (Phase 5A.3 & 5B.2)
// ---------------------------------------------------------------------------

export interface SpeechSynthesisRequest {
  text: string
  voice?: string | null
  speed?: number
}

export const SYNTHESIS_TIMEOUT_MS = 20000 // 20s timeout for Kokoro speech synthesis

/**
 * Requests speech audio (WAV) from the authenticated household-scoped TTS endpoint.
 * Returns an audio Blob (audio/wav).
 */
export async function synthesizeSpeech(
  householdId: string,
  payload: SpeechSynthesisRequest,
  signal?: AbortSignal
): Promise<Blob> {
  const blob = await apiClient<Blob>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/synthesize-speech`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      responseType: 'blob',
      timeoutMs: SYNTHESIS_TIMEOUT_MS,
      signal,
    }
  )

  // Validate blob type and boundaries
  if (!blob || blob.size === 0) {
    throw new Error('Received empty audio payload from speech service.')
  }
  return blob
}

// ---------------------------------------------------------------------------
// Conversation Session & Finalized Turn API (Phases 6A.1 & 6A.2)
// ---------------------------------------------------------------------------

export interface ConversationSessionOut {
  conversation_id: string
  household_id: string
  actor_user_id: string
  status: string
  revision: number
  ask_before_saving: boolean
  timezone: string
  active_workflow_id?: string | null
  last_interaction_at: string
  expires_at: string
  ended_at?: string | null
  created_at: string
  updated_at: string
}

export type ConversationTurnResultKind =
  | 'applied'
  | 'awaiting_confirmation'
  | 'clarify'
  | 'query_result'
  | 'no_action'
  | 'rejected'
  | 'error'

export interface ConversationTurnRequest {
  text: string
  turn_id: string
  expected_revision: number
  timezone?: string | null
}

export interface ConversationTurnResponse {
  result_kind: ConversationTurnResultKind
  conversation_id: string
  turn_id: string
  revision: number
  ask_before_saving: boolean
  display_text: string
  speakable_text: string
  workflow_id?: string | null
  workflow_revision?: number | null
  proposal_id?: string | null
  clarification_id?: string | null
  applied_activity_id?: string | null
  apply_result?: ProposalApplyResponse | null
  interpretation_result?: AssistantInterpretationResponse | null
  error_code?: string | null
}

export async function startOrResumeConversationSession(
  householdId: string,
  payload: { timezone?: string; resume_existing?: boolean; ask_before_saving?: boolean } = {},
  signal?: AbortSignal
): Promise<ConversationSessionOut> {
  return apiClient<ConversationSessionOut>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/sessions`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function getConversationSession(
  householdId: string,
  conversationId: string,
  signal?: AbortSignal
): Promise<ConversationSessionOut> {
  return apiClient<ConversationSessionOut>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/sessions/${encodeURIComponent(conversationId)}`,
    {
      method: 'GET',
      signal,
    }
  )
}

export async function updateConversationSessionPolicy(
  householdId: string,
  conversationId: string,
  payload: { ask_before_saving: boolean; expected_revision: number },
  signal?: AbortSignal
): Promise<ConversationSessionOut> {
  return apiClient<ConversationSessionOut>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/sessions/${encodeURIComponent(conversationId)}/policy`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function endConversationSession(
  householdId: string,
  conversationId: string,
  payload?: { expected_revision?: number },
  signal?: AbortSignal
): Promise<ConversationSessionOut> {
  return apiClient<ConversationSessionOut>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/sessions/${encodeURIComponent(conversationId)}/end`,
    {
      method: 'POST',
      body: payload ? JSON.stringify(payload) : undefined,
      signal,
    }
  )
}

export async function submitFinalizedConversationTurn(
  householdId: string,
  conversationId: string,
  payload: ConversationTurnRequest,
  signal?: AbortSignal
): Promise<ConversationTurnResponse> {
  return apiClient<ConversationTurnResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/sessions/${encodeURIComponent(conversationId)}/turns`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      timeoutMs: 30000,
      signal,
    }
  )
}

export interface ActivityListFilterParams {
  q?: string
  status?: ActivityStatus
  unscheduled_only?: boolean
  from_date?: string
  to_date?: string
  include_archived?: boolean
  limit?: number
  offset?: number
}

export async function fetchActivitiesList(
  householdId: string,
  params: ActivityListFilterParams = {},
  signal?: AbortSignal
): Promise<ListActivitiesResponse> {
  const qs = new URLSearchParams()
  if (params.q && params.q.trim()) qs.set('q', params.q.trim())
  if (params.status) qs.set('status', params.status)
  if (params.unscheduled_only) qs.set('unscheduled_only', 'true')
  if (params.from_date) qs.set('from_date', params.from_date)
  if (params.to_date) qs.set('to_date', params.to_date)
  if (params.include_archived) qs.set('include_archived', 'true')
  if (params.limit !== undefined) qs.set('limit', String(params.limit))
  if (params.offset !== undefined) qs.set('offset', String(params.offset))

  const queryStr = qs.toString()
  const path = `/api/v1/households/${encodeURIComponent(householdId)}/activities${queryStr ? `?${queryStr}` : ''}`
  return apiClient<ListActivitiesResponse>(path, { method: 'GET', signal })
}

export async function fetchActivityDetail(
  householdId: string,
  activityId: string,
  signal?: AbortSignal
): Promise<SavedActivity> {
  return apiClient<SavedActivity>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/${encodeURIComponent(activityId)}`,
    { method: 'GET', signal }
  )
}

export interface ManualCreateActivityPayload {
  title: string
  description?: string | null
  location?: string | null
  subject_type?: SubjectType
  subject_child_id?: string | null
  scheduled_date?: string | null
  scheduled_start?: string | null
  scheduled_end?: string | null
}

export interface ManualUpdateActivityPayload {
  expected_version: number
  title?: string | null
  description?: string | null
  location?: string | null
  status?: ActivityStatus
  scheduled_date?: string | null
  scheduled_start?: string | null
  scheduled_end?: string | null
  clear_fields?: string[]
}

export async function createActivity(
  householdId: string,
  payload: ManualCreateActivityPayload,
  idempotencyKey?: string,
  signal?: AbortSignal
): Promise<SavedActivity> {
  const headers: Record<string, string> = {}
  if (idempotencyKey) {
    headers['Idempotency-Key'] = idempotencyKey
  }
  return apiClient<SavedActivity>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities`,
    {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function updateActivity(
  householdId: string,
  activityId: string,
  payload: ManualUpdateActivityPayload,
  signal?: AbortSignal
): Promise<SavedActivity> {
  return apiClient<SavedActivity>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/${encodeURIComponent(activityId)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function cancelActivity(
  householdId: string,
  activityId: string,
  expectedVersion: number,
  signal?: AbortSignal
): Promise<SavedActivity> {
  return updateActivity(
    householdId,
    activityId,
    {
      expected_version: expectedVersion,
      status: 'cancelled',
    },
    signal
  )
}

export interface PermanentDeleteActivityItem {
  activity_id: string
  expected_version: number
}

export interface PermanentDeleteActivitiesResponse {
  deleted_ids: string[]
  deleted_count: number
}

export async function permanentDeleteActivities(
  householdId: string,
  items: PermanentDeleteActivityItem[],
  signal?: AbortSignal
): Promise<PermanentDeleteActivitiesResponse> {
  return apiClient<PermanentDeleteActivitiesResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities/permanent-delete`,
    {
      method: 'POST',
      body: JSON.stringify({ items }),
      signal,
    }
  )
}
