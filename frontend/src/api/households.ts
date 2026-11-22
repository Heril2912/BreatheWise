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
