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

export type ValidatedPreviewOperation = CreateActivityPreview | UpdateActivityPreview

export interface CandidateActivitySummary {
  id: string
  title: string
  status: ActivityStatus
  scheduled_date?: string | null
  scheduled_start?: string | null
  subject_type: SubjectType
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
}

export interface AssistantNoActionResponse {
  result_kind: 'no_action'
  reason: string
  preserved_intent?: string | null
  assistant_message?: string | null
}

export interface AssistantErrorResponse {
  result_kind: 'error'
  error_code: string
  message: string
}

export type AssistantInterpretationResponse =
  | AssistantProposeResponse
  | AssistantClarifyResponse
  | AssistantQueryResponse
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
}

export interface ProposalRejectResponse {
  result_kind: 'proposal_rejected'
  proposal_id: string
  workflow_id: string
  rejected_at: string
  message: string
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
  signal?: AbortSignal
): Promise<ListActivitiesResponse> {
  return apiClient<ListActivitiesResponse>(
    `/api/v1/households/${encodeURIComponent(householdId)}/activities?limit=50`,
    {
      method: 'GET',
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

export async function setConversationFocus(
  householdId: string,
  conversationId: string,
  activityId: string,
  expectedRevision: number,
  signal?: AbortSignal
): Promise<ConversationStateOut> {
  return apiClient<ConversationStateOut>(
    `/api/v1/households/${encodeURIComponent(householdId)}/assistant/conversations/${encodeURIComponent(conversationId)}/focus`,
    {
      method: 'POST',
      body: JSON.stringify({ activity_id: activityId, expected_revision: expectedRevision }),
      signal,
    }
  )
}
