/**
 * BreatheWise Central API Client
 *
 * Provides consistent error handling, request cancellation via AbortSignal,
 * CSRF management, timeouts, and safe response parsing.
 */

export interface ApiClientOptions extends RequestInit {
  timeoutMs?: number
  skipCsrf?: boolean
  responseType?: 'json' | 'blob'
}

export class ApiError extends Error {
  public status: number
  public isNetworkError: boolean
  public isTimeout: boolean
  public isAborted: boolean
  public detail?: string | string[]
  public code?: string

  constructor(message: string, options: {
    status?: number
    isNetworkError?: boolean
    isTimeout?: boolean
    isAborted?: boolean
    detail?: string | string[]
    code?: string
  } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = options.status || 0
    this.isNetworkError = options.isNetworkError || false
    this.isTimeout = options.isTimeout || false
    this.isAborted = options.isAborted || false
    this.detail = options.detail
    this.code = options.code
  }
}

const DEFAULT_TIMEOUT_MS = 15000

function getCookie(name: string): string | null {
  if (typeof document === 'undefined') return null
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

export async function apiClient<T>(
  url: string,
  options: ApiClientOptions = {}
): Promise<T> {
  const {
    timeoutMs = DEFAULT_TIMEOUT_MS,
    skipCsrf = false,
    responseType = 'json',
    headers: customHeaders,
    ...fetchOpts
  } = options
  const headers = new Headers(customHeaders || {})

  if (!headers.has('Content-Type') && fetchOpts.body && !(fetchOpts.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }

  const method = (fetchOpts.method || 'GET').toUpperCase()
  if (!skipCsrf && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCsrfToken()
    if (csrf) {
      headers.set('X-CSRF-Token', csrf)
    }
  }

  // Handle AbortSignal and timeout together
  const timeoutController = new AbortController()
  let timerId: ReturnType<typeof setTimeout> | null = null

  if (timeoutMs > 0) {
    timerId = setTimeout(() => {
      timeoutController.abort(new ApiError(`Request timeout after ${timeoutMs}ms`, { isTimeout: true }))
    }, timeoutMs)
  }

  // Link caller signal if provided
  let effectiveSignal: AbortSignal = timeoutController.signal
  if (fetchOpts.signal) {
    const callerSignal = fetchOpts.signal
    if (callerSignal.aborted) {
      if (timerId) clearTimeout(timerId)
      throw new ApiError('Request aborted by caller', { isAborted: true })
    }
    const combinedController = new AbortController()
    callerSignal.addEventListener('abort', () => {
      combinedController.abort(new ApiError('Request aborted by caller', { isAborted: true }))
    })
    timeoutController.signal.addEventListener('abort', () => {
      combinedController.abort(timeoutController.signal.reason)
    })
    effectiveSignal = combinedController.signal
  }

  try {
    const response = await fetch(url, {
      ...fetchOpts,
      headers,
      credentials: 'include',
      signal: effectiveSignal,
    })

    if (!response.ok) {
      let errorMessage = 'An unexpected error occurred.'
      let errorDetail: string | string[] | undefined
      let errorCode: string | undefined
      try {
        const errorData = await response.json()
        if (errorData.detail) {
          if (typeof errorData.detail === 'string') {
            errorMessage = errorData.detail
            errorDetail = errorData.detail
          } else if (Array.isArray(errorData.detail)) {
            errorDetail = errorData.detail
            errorMessage =
              errorData.detail
                .map((d: { msg?: string }) => d.msg)
                .filter(Boolean)
                .join(' ') || errorMessage
          } else if (typeof errorData.detail === 'object' && errorData.detail !== null) {
            if (errorData.detail.message) {
              errorMessage = errorData.detail.message
            }
            if (errorData.detail.code) {
              errorCode = errorData.detail.code
            }
            errorDetail = errorData.detail.message || JSON.stringify(errorData.detail)
          }
        }
      } catch {
        errorMessage = response.statusText || `Request failed with status ${response.status}`
      }

      throw new ApiError(errorMessage, {
        status: response.status,
        detail: errorDetail,
        code: errorCode,
      })
    }

    // Handle empty 204 or responses with zero content-length
    if (response.status === 204) {
      return {} as T
    }

    if (responseType === 'blob') {
      const blob = await response.blob()
      return blob as unknown as T
    }

    const contentType = response.headers.get('content-type')
    if (contentType && contentType.includes('application/json')) {
      const text = await response.text()
      return text ? (JSON.parse(text) as T) : ({} as T)
    }

    return {} as T
  } catch (err: unknown) {
    if (err instanceof ApiError) {
      throw err
    }
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError('Request was aborted.', { isAborted: true })
    }
    if (err instanceof TypeError && err.message.includes('fetch')) {
      throw new ApiError('Unable to connect to server. Please check your connection.', { isNetworkError: true })
    }
    throw new ApiError(err instanceof Error ? err.message : 'Unknown error during request.')
  } finally {
    if (timerId) clearTimeout(timerId)
  }
}
