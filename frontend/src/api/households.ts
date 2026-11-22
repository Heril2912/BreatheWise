/**
 * BreatheWise Households API Client
 */

import { getCsrfToken } from './auth'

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

async function request<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (!headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json')
  }

  const method = (options.method || 'GET').toUpperCase()
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCsrfToken()
    if (csrf) {
      headers.set('X-CSRF-Token', csrf)
    }
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
    credentials: 'include',
  })

  if (!response.ok) {
    let errorMessage = 'An unexpected error occurred.'
    try {
      const errorData = await response.json()
      if (errorData.detail) {
        if (typeof errorData.detail === 'string') {
          errorMessage = errorData.detail
        } else if (Array.isArray(errorData.detail)) {
          errorMessage =
            errorData.detail
              .map((d: { msg?: string }) => d.msg)
              .filter(Boolean)
              .join(' ') || errorMessage
        }
      }
    } catch {
      errorMessage = response.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }

  return response.json() as Promise<T>
}

export async function createHousehold(
  payload: CreateHouseholdPayload,
  idempotencyKey?: string
): Promise<HouseholdDetailResponse> {
  const headers: Record<string, string> = {}
  if (idempotencyKey) {
    headers['Idempotency-Key'] = idempotencyKey
  }

  return request<HouseholdDetailResponse>('/households', {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
  })
}

export async function getMyHouseholds(): Promise<HouseholdMembershipListResponse> {
  return request<HouseholdMembershipListResponse>('/me/households')
}

export async function getHousehold(
  householdId: string
): Promise<HouseholdDetailResponse> {
  return request<HouseholdDetailResponse>(`/households/${householdId}`)
}

export async function getHouseholdMembers(
  householdId: string
): Promise<MemberDirectoryResponse> {
  return request<MemberDirectoryResponse>(`/households/${householdId}/members`)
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
  householdId: string
): Promise<InvitationCreateResponse> {
  return request<InvitationCreateResponse>(`/households/${householdId}/invitations`, {
    method: 'POST',
  })
}

export async function getInvitations(
  householdId: string
): Promise<InvitationListResponse> {
  return request<InvitationListResponse>(`/households/${householdId}/invitations`)
}

export async function revokeInvitation(
  householdId: string,
  invitationId: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/invitations/${invitationId}/revoke`,
    {
      method: 'POST',
    }
  )
}

export async function reviewInvitation(
  token: string
): Promise<InvitationReviewResponse> {
  return request<InvitationReviewResponse>('/household-invitations/review', {
    method: 'POST',
    body: JSON.stringify({ token }),
  })
}

export async function acceptInvitation(
  token: string
): Promise<InvitationAcceptResponse> {
  return request<InvitationAcceptResponse>('/household-invitations/accept', {
    method: 'POST',
    body: JSON.stringify({ token }),
  })
}

export async function changeMemberRole(
  householdId: string,
  userId: string,
  newRole: 'administrator' | 'member',
  currentPassword: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/members/${userId}/role`,
    {
      method: 'POST',
      body: JSON.stringify({ new_role: newRole, current_password: currentPassword }),
    }
  )
}

export async function removeMember(
  householdId: string,
  userId: string,
  currentPassword: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/members/${userId}/remove`,
    {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword }),
    }
  )
}

export async function leaveHousehold(
  householdId: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(`/households/${householdId}/leave`, {
    method: 'POST',
  })
}

// --- PHASE 1C.3: CHILD PROFILES & GUARDIANSHIP API ---

export interface ChildProfileSummary {
  id: string
  household_id: string
  display_name: string
  age_group: 'infant' | 'toddler' | 'child' | 'teen' | null
  status: 'active' | 'archived'
  version: number
  created_at: string
  updated_at: string
}

export interface GuardianEntry {
  user_id: string
  display_name: string
  status: 'active' | 'inactive'
  is_current_user: boolean
  created_at: string
}

export interface ChildProfileDetailResponse {
  child: ChildProfileSummary
  guardians: GuardianEntry[]
}

export interface ChildProfileListResponse {
  children: ChildProfileSummary[]
}

export interface GuardianInvitationReviewResponse {
  invitation_id: string
  child_id: string
  child_display_name: string
  proposing_guardian_name: string
  expires_at: string
  status: 'pending' | 'accepted' | 'declined' | 'cancelled' | 'expired'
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

export async function getChildProfiles(
  householdId: string
): Promise<ChildProfileListResponse> {
  return request<ChildProfileListResponse>(`/households/${householdId}/children`)
}

export async function createChildProfile(
  householdId: string,
  payload: {
    display_name: string
    age_group?: 'infant' | 'toddler' | 'child' | 'teen' | null
    confirm_management: boolean
  }
): Promise<ChildProfileDetailResponse> {
  return request<ChildProfileDetailResponse>(`/households/${householdId}/children`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function getChildDetail(
  householdId: string,
  childId: string
): Promise<ChildProfileDetailResponse> {
  return request<ChildProfileDetailResponse>(
    `/households/${householdId}/children/${childId}`
  )
}

export async function updateChildProfile(
  householdId: string,
  childId: string,
  payload: {
    display_name: string
    age_group?: 'infant' | 'toddler' | 'child' | 'teen' | null
    version: number
  }
): Promise<ChildProfileSummary> {
  return request<ChildProfileSummary>(
    `/households/${householdId}/children/${childId}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }
  )
}

export async function archiveChildProfile(
  householdId: string,
  childId: string,
  payload: {
    current_password: string
    version: number
  }
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/archive`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    }
  )
}

export async function proposeGuardian(
  householdId: string,
  childId: string,
  payload: {
    proposed_adult_user_id: string
    current_password: string
  }
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/guardians/propose`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    }
  )
}

export async function cancelGuardianInvitation(
  householdId: string,
  childId: string,
  invitationId: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/guardians/invitations/${invitationId}/cancel`,
    {
      method: 'POST',
    }
  )
}

export async function getMyPendingGuardianInvitations(
  householdId: string
): Promise<GuardianInvitationListResponse> {
  return request<GuardianInvitationListResponse>(
    `/households/${householdId}/guardian-invitations/pending`
  )
}

export async function respondToGuardianInvitation(
  householdId: string,
  invitationId: string,
  accept: boolean
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/guardian-invitations/${invitationId}/respond?accept=${accept}`,
    {
      method: 'POST',
    }
  )
}

export async function relinquishGuardianship(
  householdId: string,
  childId: string,
  currentPassword: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>(
    `/households/${householdId}/children/${childId}/guardians/relinquish`,
    {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword }),
    }
  )
}

export async function getPrivacyPreferences(
  householdId: string
): Promise<PrivacyPreferenceResponse> {
  return request<PrivacyPreferenceResponse>(
    `/households/${householdId}/privacy-preferences`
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
  }
): Promise<PrivacyPreferenceResponse> {
  return request<PrivacyPreferenceResponse>(
    `/households/${householdId}/privacy-preferences`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    }
  )
}
