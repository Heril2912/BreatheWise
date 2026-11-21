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
