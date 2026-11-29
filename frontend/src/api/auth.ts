/**
 * BreatheWise Authentication & Session API Client
 */

import { apiClient, getCsrfToken, ApiError, type ApiClientOptions } from './client'

export { getCsrfToken, ApiError }

export interface UserProfile {
  id: string
  displayName: string
  email: string
  emailVerified: boolean
  recoveryCodesAcknowledged: boolean
}

export interface AuthSuccessResponse {
  user: UserProfile
  activeHousehold: null
}

export interface RegisterResponse {
  user: UserProfile
  recoveryCodes: string[]
}

export interface ActionSuccessResponse {
  success: boolean
  message?: string
}

export interface RegenerateCodesResponse {
  recoveryCodes: string[]
}

const API_BASE = '/api/v1/auth'

async function authRequest<T>(
  endpoint: string,
  options: ApiClientOptions = {}
): Promise<T> {
  return apiClient<T>(`${API_BASE}${endpoint}`, options)
}

export async function fetchCsrfToken(signal?: AbortSignal): Promise<{ csrf_token: string }> {
  return authRequest<{ csrf_token: string }>('/csrf', { signal })
}

export async function getMe(signal?: AbortSignal): Promise<AuthSuccessResponse> {
  const data = await authRequest<{
    user: {
      id: string
      display_name: string
      email: string
      email_verified: boolean
      recovery_codes_acknowledged: boolean
    }
    active_household: null
  }>('/me', { signal })

  return {
    user: {
      id: data.user.id,
      displayName: data.user.display_name,
      email: data.user.email,
      emailVerified: data.user.email_verified,
      recoveryCodesAcknowledged: data.user.recovery_codes_acknowledged,
    },
    activeHousehold: null,
  }
}

export async function registerUser(
  displayName: string,
  email: string,
  password: string,
  signal?: AbortSignal
): Promise<RegisterResponse> {
  try {
    await fetchCsrfToken(signal)
  } catch {
    // Continue even if preflight fails
  }

  const data = await authRequest<{
    user: {
      id: string
      display_name: string
      email: string
      email_verified: boolean
      recovery_codes_acknowledged: boolean
    }
    recovery_codes: string[]
  }>('/register', {
    method: 'POST',
    body: JSON.stringify({
      display_name: displayName,
      email,
      password,
    }),
    signal,
  })

  return {
    user: {
      id: data.user.id,
      displayName: data.user.display_name,
      email: data.user.email,
      emailVerified: data.user.email_verified,
      recoveryCodesAcknowledged: data.user.recovery_codes_acknowledged,
    },
    recoveryCodes: data.recovery_codes,
  }
}

export async function loginUser(
  email: string,
  password: string,
  signal?: AbortSignal
): Promise<AuthSuccessResponse> {
  try {
    await fetchCsrfToken(signal)
  } catch {
    // Continue
  }

  const data = await authRequest<{
    user: {
      id: string
      display_name: string
      email: string
      email_verified: boolean
      recovery_codes_acknowledged: boolean
    }
    active_household: null
  }>('/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
    signal,
  })

  return {
    user: {
      id: data.user.id,
      displayName: data.user.display_name,
      email: data.user.email,
      emailVerified: data.user.email_verified,
      recoveryCodesAcknowledged: data.user.recovery_codes_acknowledged,
    },
    activeHousehold: null,
  }
}

export async function logoutUser(signal?: AbortSignal): Promise<ActionSuccessResponse> {
  return authRequest<ActionSuccessResponse>('/logout', {
    method: 'POST',
    signal,
  })
}

export async function logoutAllUser(
  currentPassword: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return authRequest<ActionSuccessResponse>('/logout-all', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword }),
    signal,
  })
}

export async function changePassword(
  currentPassword: string,
  newPassword: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return authRequest<ActionSuccessResponse>('/password/change', {
    method: 'POST',
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
    signal,
  })
}

export async function acknowledgeRecoveryCodes(signal?: AbortSignal): Promise<ActionSuccessResponse> {
  return authRequest<ActionSuccessResponse>('/recovery-codes/acknowledge', {
    method: 'POST',
    signal,
  })
}

export async function regenerateRecoveryCodes(
  currentPassword: string,
  signal?: AbortSignal
): Promise<RegenerateCodesResponse> {
  const data = await authRequest<{ recovery_codes: string[] }>(
    '/recovery-codes/regenerate',
    {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword }),
      signal,
    }
  )
  return { recoveryCodes: data.recovery_codes }
}

export async function recoverUser(
  email: string,
  recoveryCode: string,
  newPassword: string,
  signal?: AbortSignal
): Promise<ActionSuccessResponse> {
  return authRequest<ActionSuccessResponse>('/recover', {
    method: 'POST',
    body: JSON.stringify({
      email,
      recovery_code: recoveryCode,
      new_password: newPassword,
    }),
    signal,
  })
}

export interface UserLocationResponse {
  has_location: boolean
  approximate_latitude?: number | null
  approximate_longitude?: number | null
  accuracy_meters?: number | null
  source?: string | null
  label?: string | null
  acquired_at?: string | null
  updated_at?: string | null
  device_location_enabled: boolean
}

export async function getMyLocation(signal?: AbortSignal): Promise<UserLocationResponse> {
  return authRequest<UserLocationResponse>('/me/location', { method: 'GET', signal })
}

export async function updateMyLocation(
  payload: {
    latitude?: number | null
    longitude?: number | null
    accuracy_meters?: number | null
    source?: string | null
    label?: string | null
    acquired_at?: string | null
    device_location_enabled?: boolean | null
  },
  signal?: AbortSignal
): Promise<UserLocationResponse> {
  return authRequest<UserLocationResponse>('/me/location', {
    method: 'PUT',
    body: JSON.stringify(payload),
    signal,
  })
}

export async function clearMyLocation(signal?: AbortSignal): Promise<UserLocationResponse> {
  return authRequest<UserLocationResponse>('/me/location', {
    method: 'DELETE',
    signal,
  })
}
