import { getMyLocation, updateMyLocation, type UserLocationResponse } from '../api/auth'

export interface GeolocationAcquireResult {
  ok: boolean
  status: 'granted' | 'denied' | 'timeout' | 'unavailable' | 'unsupported' | 'cancelled'
  location?: UserLocationResponse
  message?: string
}

const inFlightUsers = new Set<string>()

function setupAttemptKey(userId: string): string {
  return `bw_device_loc_setup_${userId}`
}

export async function acquireAndSaveDeviceLocation(
  expectedUserId?: string,
  getActiveUserId?: () => string | null | undefined
): Promise<GeolocationAcquireResult> {
  if (typeof window === 'undefined' || !('geolocation' in navigator)) {
    return {
      ok: false,
      status: 'unsupported',
      message: 'Browser geolocation is not supported in this context.',
    }
  }
  if (!window.isSecureContext) {
    return {
      ok: false,
      status: 'unsupported',
      message: 'Device location requires a secure (HTTPS or localhost) context.',
    }
  }

  return new Promise<GeolocationAcquireResult>((resolve) => {
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        if (expectedUserId && getActiveUserId && getActiveUserId() !== expectedUserId) {
          resolve({ ok: false, status: 'cancelled' })
          return
        }
        try {
          const updated = await updateMyLocation({
            latitude: pos.coords.latitude,
            longitude: pos.coords.longitude,
            accuracy_meters: Number.isFinite(pos.coords.accuracy) ? pos.coords.accuracy : null,
            source: 'browser_geolocation',
            acquired_at: new Date(pos.timestamp || Date.now()).toISOString(),
          })
          resolve({ ok: true, status: 'granted', location: updated })
        } catch (err) {
          resolve({
            ok: false,
            status: 'unavailable',
            message: err instanceof Error ? err.message : 'Unable to save device location.',
          })
        }
      },
      (err) => {
        if (err.code === err.PERMISSION_DENIED) {
          resolve({
            ok: false,
            status: 'denied',
            message:
              'Location permission was denied. Manage site permissions in your browser settings.',
          })
        } else if (err.code === err.TIMEOUT) {
          resolve({
            ok: false,
            status: 'timeout',
            message: 'Location request timed out. You can retry from Household Privacy settings.',
          })
        } else {
          resolve({
            ok: false,
            status: 'unavailable',
            message: 'Device location is currently unavailable.',
          })
        }
      },
      {
        enableHighAccuracy: false,
        timeout: 8000,
        maximumAge: 300000,
      }
    )
  })
}

export async function runPostLoginLocationSetupOnce(
  userId: string,
  getActiveUserId: () => string | null | undefined
): Promise<void> {
  if (!userId || inFlightUsers.has(userId)) return
  try {
    if (window.sessionStorage.getItem(setupAttemptKey(userId)) === '1') return
  } catch {
    // sessionStorage unavailable; rely on inFlightUsers
  }

  inFlightUsers.add(userId)
  try {
    const existing = await getMyLocation()
    if (getActiveUserId() !== userId) return
    if (!existing.device_location_enabled || existing.has_location) {
      try {
        window.sessionStorage.setItem(setupAttemptKey(userId), '1')
      } catch {
        // ignore
      }
      return
    }

    if (typeof navigator !== 'undefined' && navigator.permissions?.query) {
      try {
        const perm = await navigator.permissions.query({ name: 'geolocation' })
        if (perm.state === 'denied') {
          try {
            window.sessionStorage.setItem(setupAttemptKey(userId), '1')
          } catch {
            // ignore
          }
          return
        }
      } catch {
        // Permissions API query unsupported for geolocation; proceed to getCurrentPosition
      }
    }

    try {
      window.sessionStorage.setItem(setupAttemptKey(userId), '1')
    } catch {
      // ignore
    }

    await acquireAndSaveDeviceLocation(userId, getActiveUserId)
  } catch {
    // Non-blocking: login and app remain fully usable
  } finally {
    inFlightUsers.delete(userId)
  }
}
