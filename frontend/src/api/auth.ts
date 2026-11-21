/**
 * BreatheWise Authentication & Session API Client
 */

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

function getCookie(name: string): string | null {
  const value = `; ${document.cookie}`
  const parts = value.split(`; ${name}=`)
  if (parts.length === 2) {
    return parts.pop()?.split(';').shift() || null
  }
  return null
}

export function getCsrfToken(): string | null {
  return getCookie('bw_csrf')
}

async function request<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers || {})
  if (!headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json')
  }

  // Include CSRF token on mutating requests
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
    credentials: 'include', // Ensure cookies are sent and received
  })

  if (!response.ok) {
    let errorMessage = 'An unexpected error occurred.'
    try {
      const errorData = await response.json()
      if (errorData.detail) {
        if (typeof errorData.detail === 'string') {
          errorMessage = errorData.detail
        } else if (Array.isArray(errorData.detail)) {
          errorMessage = errorData.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join(' ') || errorMessage
        }
      }
    } catch {
      // Fallback to HTTP status text
      errorMessage = response.statusText || errorMessage
    }
    throw new Error(errorMessage)
  }

  return response.json() as Promise<T>
}

export async function fetchCsrfToken(): Promise<{ csrf_token: string }> {
  return request<{ csrf_token: string }>('/csrf')
}

export async function getMe(): Promise<AuthSuccessResponse> {
  const data = await request<{
    user: {
      id: string
      display_name: string
      email: string
      email_verified: boolean
      recovery_codes_acknowledged: boolean
    }
    active_household: null
  }>('/me')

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
  password: string
): Promise<RegisterResponse> {
  // Ensure we have a fresh CSRF cookie if possible
  try {
    await fetchCsrfToken()
  } catch {
    // Continue even if preflight fails
  }

  const data = await request<{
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
  password: string
): Promise<AuthSuccessResponse> {
  try {
    await fetchCsrfToken()
  } catch {
    // Continue
  }

  const data = await request<{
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

export async function logoutUser(): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>('/logout', {
    method: 'POST',
  })
}

export async function logoutAllUser(
  currentPassword: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>('/logout-all', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword }),
  })
}

export async function changePassword(
  currentPassword: string,
  newPassword: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>('/password/change', {
    method: 'POST',
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
    }),
  })
}

export async function acknowledgeRecoveryCodes(): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>('/recovery-codes/acknowledge', {
    method: 'POST',
  })
}

export async function regenerateRecoveryCodes(
  currentPassword: string
): Promise<RegenerateCodesResponse> {
  const data = await request<{ recovery_codes: string[] }>(
    '/recovery-codes/regenerate',
    {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword }),
    }
  )
  return { recoveryCodes: data.recovery_codes }
}

export async function recoverUser(
  email: string,
  recoveryCode: string,
  newPassword: string
): Promise<ActionSuccessResponse> {
  return request<ActionSuccessResponse>('/recover', {
    method: 'POST',
    body: JSON.stringify({
      email,
      recovery_code: recoveryCode,
      new_password: newPassword,
    }),
  })
}
