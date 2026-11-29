/**
 * BreatheWise Households API Client
 */

import { apiClient, type ApiClientOptions } from './client'

export interface HouseholdSummary {
  id: string
  name: string
  timezone: string
  created_at: string
  role: 'administrator' | 'member'
}

export interface HouseholdDetailResponse {
  household: HouseholdSummary
  current_membership: {
    role: 'administrator' | 'member'
    status: 'active' | 'inactive'
    joined_at: string
  }
}

export interface MemberDirectoryEntry {
  user_id: string
  display_name: string
  role: 'administrator' | 'member'
  is_current_user: boolean
}

export interface MemberDirectoryResponse {
  members: MemberDirectoryEntry[]
}

export interface HouseholdMembershipListResponse {
  households: HouseholdSummary[]
}

export interface CreateHouseholdPayload {
  name: string
  timezone: string
}

const API_BASE = '/api/v1'

async function householdRequest<T>(
  endpoint: string,
  options: ApiClientOptions = {}
): Promise<T> {
  return apiClient<T>(`${API_BASE}${endpoint}`, options)
}

export async function createHousehold(
  payload: CreateHouseholdPayload,
  idempotencyKey?: string,
  signal?: AbortSignal
): Promise<HouseholdDetailResponse> {
  const headers: Record<string, string> = {}
  if (idempotencyKey) {
    headers['Idempotency-Key'] = idempotencyKey
  }

  return householdRequest<HouseholdDetailResponse>('/households', {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    signal,
  })
}

export async function getMyHouseholds(signal?: AbortSignal): Promise<HouseholdMembershipListResponse> {
  return householdRequest<HouseholdMembershipListResponse>('/me/households', { signal })
}

export async function getHousehold(
  householdId: string,
  signal?: AbortSignal
): Promise<HouseholdDetailResponse> {
  return householdRequest<HouseholdDetailResponse>(`/households/${householdId}`, { signal })
}

export async function getHouseholdMembers(
  householdId: string,
  signal?: AbortSignal
): Promise<MemberDirectoryResponse> {
  return householdRequest<MemberDirectoryResponse>(`/households/${householdId}/members`, { signal })
}

export interface InvitationCreateResponse {
  id: string
  household_id: string
  role: 'member'
  token: string
  created_at: string
  expires_at: string
}

export interface InvitationMetadata {
  id: string
  household_id: string
  role: 'member'
  created_at: string
  expires_at: string
  status: 'pending' | 'accepted' | 'expired' | 'revoked'
}

export interface InvitationListResponse {
  invitations: InvitationMetadata[]
}

export interface InvitationReviewResponse {
  household_name: string
  role_offered: 'member'
  expires_at: string
}

export interface InvitationAcceptResponse {
  household: HouseholdSummary
  current_membership: {
    role: 'administrator' | 'member'
    status: 'active' | 'inactive'
    joined_at: string
  }
  already_member: boolean
}

export interface ActionSuccessResponse {
  success: boolean
  message: string
}

export async function createInvitation(
  householdId: string,
  signal?: AbortSignal
): Promise<InvitationCreateResponse> {
  return householdRequest<InvitationCreateResponse>(`/households/${householdId}/invitations`, {
    method: 'POST',
    signal,
  })
}

export async function getInvitations(
  householdId: string,
  signal?: AbortSignal
): Promise<InvitationListResponse> {
  return householdRequest<InvitationListResponse>(`/households/${householdId}/invitations`, { signal })
}

export async function revokeInvitation(
  householdId: string,
  invitationId: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/invitations/${invitationId}/revoke`,
    {
      method: 'POST',
      signal,
    }
  )
}

export async function reviewInvitation(
  token: string,
  signal?: AbortSignal
): Promise<InvitationReviewResponse> {
  return householdRequest<InvitationReviewResponse>('/household-invitations/review', {
    method: 'POST',
    body: JSON.stringify({ token }),
    signal,
  })
}

export async function acceptInvitation(
  token: string,
  signal?: AbortSignal
): Promise<InvitationAcceptResponse> {
  return householdRequest<InvitationAcceptResponse>('/household-invitations/accept', {
    method: 'POST',
    body: JSON.stringify({ token }),
    signal,
  })
}

export async function changeMemberRole(
  householdId: string,
  userId: string,
  newRole: 'administrator' | 'member',
  currentPassword: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/members/${userId}/role`,
    {
      method: 'POST',
      body: JSON.stringify({ new_role: newRole, current_password: currentPassword }),
      signal,
    }
  )
}

export async function removeMember(
  householdId: string,
  userId: string,
  currentPassword: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/members/${userId}/remove`,
    {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword }),
      signal,
    }
  )
}

export async function leaveHousehold(
  householdId: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(`/households/${householdId}/leave`, {
    method: 'POST',
    signal,
  })
}

// --- PHASE 1C.3: CHILD PROFILES & GUARDIANSHIP API ---

export interface ChildProfileSummary {
  id: string
  household_id: string
  display_name: string
  age_group: 'infant' | 'toddler' | 'child' | 'teen' | null
  created_at: string
  version: number
}

export interface ChildProfileListResponse {
  children: ChildProfileSummary[]
}

export interface GuardianSummary {
  guardian_id: string
  user_id: string
  display_name: string
  status: 'active'
  assigned_at: string
  is_current_user: boolean
}

export interface ChildProfileDetailResponse {
  child: ChildProfileSummary
  guardians: GuardianSummary[]
}

export interface GuardianInvitationReviewResponse {
  invitation_id: string
  child_id: string
  child_display_name: string
  proposing_guardian_name: string
  expires_at: string
}

export interface GuardianInvitationListResponse {
  invitations: GuardianInvitationReviewResponse[]
}

export interface PrivacyPreferenceResponse {
  household_id: string
  user_id: string
  detail_visibility: 'private' | 'selected_adults' | 'household'
  allow_matching: boolean
  allow_busy_time: boolean
  selected_adult_ids: string[]
  version: number
  updated_at: string
}

export async function createChildProfile(
  householdId: string,
  payload: {
    display_name: string
    age_group?: 'infant' | 'toddler' | 'child' | 'teen' | null
    confirm_management: boolean
  },
  signal?: AbortSignal
): Promise<ChildProfileSummary> {
  return householdRequest<ChildProfileSummary>(`/households/${householdId}/children`, {
    method: 'POST',
    body: JSON.stringify(payload),
    signal,
  })
}

export async function getChildProfiles(
  householdId: string,
  signal?: AbortSignal
): Promise<ChildProfileListResponse> {
  return householdRequest<ChildProfileListResponse>(`/households/${householdId}/children`, { signal })
}

export async function getChildDetail(
  householdId: string,
  childId: string,
  signal?: AbortSignal
): Promise<ChildProfileDetailResponse> {
  return householdRequest<ChildProfileDetailResponse>(
    `/households/${householdId}/children/${childId}`,
    { signal }
  )
}

export async function updateChildProfile(
  householdId: string,
  childId: string,
  payload: {
    display_name: string
    age_group?: 'infant' | 'toddler' | 'child' | 'teen' | null
    version: number
  },
  signal?: AbortSignal
): Promise<ChildProfileSummary> {
  return householdRequest<ChildProfileSummary>(
    `/households/${householdId}/children/${childId}`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function archiveChildProfile(
  householdId: string,
  childId: string,
  payload: {
    current_password: string
    version: number
  },
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/archive`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function proposeGuardian(
  householdId: string,
  childId: string,
  payload: {
    proposed_adult_user_id: string
    current_password: string
  },
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/guardians/propose`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export async function cancelGuardianInvitation(
  householdId: string,
  childId: string,
  invitationId: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/guardians/invitations/${invitationId}/cancel`,
    {
      method: 'POST',
      signal,
    }
  )
}

export async function getMyPendingGuardianInvitations(
  householdId: string,
  signal?: AbortSignal
): Promise<GuardianInvitationListResponse> {
  return householdRequest<GuardianInvitationListResponse>(
    `/households/${householdId}/guardian-invitations/pending`,
    { signal }
  )
}

export async function respondToGuardianInvitation(
  householdId: string,
  invitationId: string,
  accept: boolean,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/guardian-invitations/${invitationId}/respond?accept=${accept}`,
    {
      method: 'POST',
      signal,
    }
  )
}

export async function relinquishGuardianship(
  householdId: string,
  childId: string,
  currentPassword: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return householdRequest<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/guardians/relinquish`,
    {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword }),
      signal,
    }
  )
}

export async function getPrivacyPreferences(
  householdId: string,
  signal?: AbortSignal
): Promise<PrivacyPreferenceResponse> {
  return householdRequest<PrivacyPreferenceResponse>(
    `/households/${householdId}/privacy-preferences`,
    { signal }
  )
}

export async function updatePrivacyPreferences(
  householdId: string,
  payload: {
    detail_visibility: 'private' | 'selected_adults' | 'household'
    allow_matching: boolean
    allow_busy_time: boolean
    selected_adult_ids: string[]
    version: number
  },
  signal?: AbortSignal
): Promise<PrivacyPreferenceResponse> {
  return householdRequest<PrivacyPreferenceResponse>(
    `/households/${householdId}/privacy-preferences`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
      signal,
    }
  )
}

export interface HouseholdLocationResponse {
  household_id: string
  has_location: boolean
  approximate_latitude?: number | null
  approximate_longitude?: number | null
  label?: string | null
  updated_at?: string | null
  can_edit: boolean
}

export async function getHouseholdLocation(
  householdId: string,
  signal?: AbortSignal
): Promise<HouseholdLocationResponse> {
  return householdRequest<HouseholdLocationResponse>(`/households/${householdId}/location`, {
    method: 'GET',
    signal,
  })
}

export async function updateHouseholdLocation(
  householdId: string,
  payload: { latitude: number; longitude: number; label?: string | null },
  signal?: AbortSignal
): Promise<HouseholdLocationResponse> {
  return householdRequest<HouseholdLocationResponse>(`/households/${householdId}/location`, {
    method: 'PUT',
    body: JSON.stringify(payload),
    signal,
  })
}

export async function clearHouseholdLocation(
  householdId: string,
  signal?: AbortSignal
): Promise<HouseholdLocationResponse> {
  return householdRequest<HouseholdLocationResponse>(`/households/${householdId}/location`, {
    method: 'DELETE',
    signal,
  })
}
