import { useState, useEffect, useRef, type FormEvent } from 'react'
import {
  clearMyLocation,
  getMyLocation,
  updateMyLocation,
  type UserLocationResponse,
} from '../../api/auth'
import {
  clearHouseholdLocation,
  getHouseholdLocation,
  getPrivacyPreferences,
  updateHouseholdLocation,
  updatePrivacyPreferences,
  type HouseholdLocationResponse,
  type PrivacyPreferenceResponse,
  type MemberDirectoryEntry,
} from '../../api/households'
import { acquireAndSaveDeviceLocation } from '../../shared/deviceLocation'
import '../household/AdminDashboardPage.css'

interface HouseholdPrivacyModalProps {
  isOpen: boolean
  onClose: () => void
  householdId: string
  householdName: string
  members: MemberDirectoryEntry[]
}

export function HouseholdPrivacyModal({
  isOpen,
  onClose,
  householdId,
  householdName,
  members,
}: HouseholdPrivacyModalProps) {
  const [pref, setPref] = useState<PrivacyPreferenceResponse | null>(null)
  const [visibility, setVisibility] = useState<'private' | 'selected_adults' | 'household'>(
    'private'
  )
  const [allowMatching, setAllowMatching] = useState(false)
  const [allowBusyTime, setAllowBusyTime] = useState(false)
  const [selectedAdults, setSelectedAdults] = useState<string[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [statusType, setStatusType] = useState<'error' | 'success' | 'info'>('info')
  const [userLocation, setUserLocation] = useState<UserLocationResponse | null>(null)
  const [householdLocation, setHouseholdLocation] = useState<HouseholdLocationResponse | null>(null)
  const [locationBusy, setLocationBusy] = useState(false)
  const [locationMessage, setLocationMessage] = useState<string | null>(null)
  const [manualLat, setManualLat] = useState('')
  const [manualLon, setManualLon] = useState('')
  const [manualLabel, setManualLabel] = useState('')
  const [locationMode, setLocationMode] = useState<'auto' | 'manual' | 'off'>('auto')
  const closeBtnRef = useRef<HTMLButtonElement>(null)
  const previousFocusRef = useRef<HTMLElement | null>(null)

  useEffect(() => {
    if (!isOpen) return
    previousFocusRef.current = document.activeElement as HTMLElement | null
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isSaving && !locationBusy) {
        onClose()
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    setTimeout(() => closeBtnRef.current?.focus(), 0)
    return () => {
      window.removeEventListener('keydown', handleKeyDown)
      previousFocusRef.current?.focus?.()
    }
  }, [isOpen, isSaving, locationBusy, onClose])

  const otherMembers = members.filter((m) => !m.is_current_user)

  useEffect(() => {
    let ignore = false
    if (isOpen) {
      Promise.all([
        getPrivacyPreferences(householdId),
        getMyLocation().catch(() => null),
        getHouseholdLocation(householdId).catch(() => null),
      ])
        .then(([data, uLoc, hLoc]) => {
          if (!ignore) {
            setPref(data)
            setVisibility(data.detail_visibility)
            setAllowMatching(data.allow_matching)
            setAllowBusyTime(data.allow_busy_time)
            setSelectedAdults(data.selected_adult_ids || [])
            setUserLocation(uLoc)
            setHouseholdLocation(hLoc)
            if (uLoc) {
              if (!uLoc.device_location_enabled) {
                setLocationMode('off')
              } else if (uLoc.source === 'manual_approximate') {
                setLocationMode('manual')
              } else {
                setLocationMode('auto')
              }
            }
            if (uLoc?.approximate_latitude != null && uLoc?.approximate_longitude != null) {
              setManualLat(uLoc.approximate_latitude.toFixed(2))
              setManualLon(uLoc.approximate_longitude.toFixed(2))
              setManualLabel(uLoc.label || '')
            }
            setIsLoading(false)
          }
        })
        .catch((err: unknown) => {
          if (!ignore) {
            setStatusType('error')
            setStatusMessage(
              err instanceof Error ? err.message : 'Unable to load privacy preferences.'
            )
            setIsLoading(false)
          }
        })
    }
    return () => {
      ignore = true
    }
  }, [isOpen, householdId])

  if (!isOpen) return null

  const handleToggleAdult = (userId: string) => {
    setSelectedAdults((prev) =>
      prev.includes(userId) ? prev.filter((id) => id !== userId) : [...prev, userId]
    )
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!pref) return

    setIsSaving(true)
    setStatusMessage(null)
    try {
      const updated = await updatePrivacyPreferences(householdId, {
        detail_visibility: visibility,
        allow_matching: allowMatching,
        allow_busy_time: allowBusyTime,
        selected_adult_ids: visibility === 'selected_adults' ? selectedAdults : [],
        version: pref.version,
      })
      setPref(updated)
      setStatusType('success')
      setStatusMessage('Privacy preferences saved successfully.')
      onClose()
    } catch (err: unknown) {
      setStatusType('error')
      setStatusMessage(
        err instanceof Error ? err.message : 'Failed to save preferences. Please refresh and retry.'
      )
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="privacy-modal-title"
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(15, 36, 29, 0.45)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1rem',
        zIndex: 100,
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSaving) onClose()
      }}
    >
      <div
        style={{
          backgroundColor: 'var(--bw-color-surface, #24262A)',
          border: '1px solid var(--bw-color-border, #3A3D43)',
          borderRadius: '12px',
          maxWidth: '520px',
          width: '100%',
          maxHeight: '90vh',
          overflowY: 'auto',
          padding: '1.75rem',
          boxShadow: '0 20px 40px rgba(0, 0, 0, 0.6)',
          color: 'var(--bw-color-text, #F2F4F1)',
        }}
      >
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            marginBottom: '1.25rem',
          }}
        >
          <div>
            <h2
              id="privacy-modal-title"
              style={{
                margin: 0,
                fontSize: '1.25rem',
                fontWeight: 500,
                color: '#F2F4F1',
                fontFamily: 'var(--bw-font-sans)',
              }}
            >
              Household privacy preferences
            </h2>
            <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.8125rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
              Saved defaults for {householdName}. Administrators cannot alter your personal choices.
            </p>
          </div>
          <button type="button" className="inline-action-btn" onClick={onClose} disabled={isSaving}>
            ✕
          </button>
        </div>

        {statusMessage && (
          <div
            className={`status-banner ${
              statusType === 'error'
                ? 'status-banner-error'
                : statusType === 'success'
                ? 'status-banner-success'
                : 'status-banner-info'
            }`}
            style={{ marginBottom: '1rem' }}
          >
            <span>{statusMessage}</span>
          </div>
        )}

        {isLoading ? (
          <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
            Loading your privacy preferences...
          </p>
        ) : (
          <form onSubmit={handleSubmit}>
            {/* Control 1: Detail Visibility */}
            <div style={{ marginBottom: '1.25rem' }}>
              <label
                style={{
                  display: 'block',
                  fontWeight: 600,
                  fontSize: '0.875rem',
                  color: 'var(--bw-color-text, #F2F4F1)',
                  marginBottom: '0.375rem',
                }}
              >
                Default plan & journey detail visibility
              </label>
              <p
                style={{
                  margin: '0 0 0.5rem 0',
                  fontSize: '0.75rem',
                  color: 'var(--bw-color-text-muted, #B4B8B2)',
                  lineHeight: 1.4,
                }}
              >
                Determines who in this household can see full details of your upcoming plans by default.
              </p>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.8125rem' }}>
                  <input
                    type="radio"
                    name="detail_visibility"
                    value="private"
                    checked={visibility === 'private'}
                    onChange={() => setVisibility('private')}
                    disabled={isSaving}
                  />
                  <span>
                    <strong>Private</strong> – Only you can view plan and journey details.
                  </span>
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.8125rem' }}>
                  <input
                    type="radio"
                    name="detail_visibility"
                    value="selected_adults"
                    checked={visibility === 'selected_adults'}
                    onChange={() => setVisibility('selected_adults')}
                    disabled={isSaving}
                  />
                  <span>
                    <strong>Selected adults</strong> – Visible only to specific active household members.
                  </span>
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.8125rem' }}>
                  <input
                    type="radio"
                    name="detail_visibility"
                    value="household"
                    checked={visibility === 'household'}
                    onChange={() => setVisibility('household')}
                    disabled={isSaving}
                  />
                  <span>
                    <strong>Household</strong> – Visible to all active adult members in this household.
                  </span>
                </label>
              </div>

              {/* Selected Adults Sub-selection */}
              {visibility === 'selected_adults' && (
                <div
                  style={{
                    marginTop: '0.75rem',
                    padding: '0.75rem',
                    backgroundColor: 'var(--bw-color-raised, #2C2F34)',
                    borderRadius: '6px',
                  }}
                >
                  <span style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                    Choose adult members:
                  </span>
                  {otherMembers.length > 0 ? (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.375rem', marginTop: '0.375rem' }}>
                      {otherMembers.map((m) => (
                        <label
                          key={m.user_id}
                          style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', fontSize: '0.8125rem' }}
                        >
                          <input
                            type="checkbox"
                            checked={selectedAdults.includes(m.user_id)}
                            onChange={() => handleToggleAdult(m.user_id)}
                            disabled={isSaving}
                          />
                          <span>{m.display_name}</span>
                        </label>
                      ))}
                    </div>
                  ) : (
                    <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                      No other active adult members currently belong to this household.
                    </p>
                  )}
                </div>
              )}
            </div>

            {/* Control 2: Journey Matching Permission */}
            <div
              style={{
                marginBottom: '1.25rem',
                borderTop: '1px solid var(--bw-color-border, #3A3D43)',
                paddingTop: '1rem',
              }}
            >
              <label
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: '0.5rem',
                  fontSize: '0.8125rem',
                  cursor: 'pointer',
                }}
              >
                <input
                  type="checkbox"
                  checked={allowMatching}
                  onChange={(e) => setAllowMatching(e.target.checked)}
                  disabled={isSaving}
                  style={{ marginTop: '0.2rem' }}
                />
                <div>
                  <span style={{ fontWeight: 600, color: 'var(--bw-color-text, #F2F4F1)' }}>
                    Allow future journey matching (Off by default)
                  </span>
                  <p
                    style={{
                      margin: '0.25rem 0 0 0',
                      fontSize: '0.75rem',
                      color: 'var(--bw-color-text-muted, #B4B8B2)',
                      lineHeight: 1.4,
                    }}
                  >
                    Permits automated household ride-share discovery for upcoming sustainable journeys.
                    Granting matching permission does not publish your route addresses or appointment titles.
                  </p>
                </div>
              </label>
            </div>

            {/* Control 3: Busy-Time Calendar Permission */}
            <div
              style={{
                marginBottom: '1.5rem',
                borderTop: '1px solid var(--bw-color-border, #3A3D43)',
                paddingTop: '1rem',
              }}
            >
              <label
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: '0.5rem',
                  fontSize: '0.8125rem',
                  cursor: 'pointer',
                }}
              >
                <input
                  type="checkbox"
                  checked={allowBusyTime}
                  onChange={(e) => setAllowBusyTime(e.target.checked)}
                  disabled={isSaving}
                  style={{ marginTop: '0.2rem' }}
                />
                <div>
                  <span style={{ fontWeight: 600, color: 'var(--bw-color-text, #F2F4F1)' }}>
                    Allow busy-time calendar use for scheduling (Off by default)
                  </span>
                  <p
                    style={{
                      margin: '0.25rem 0 0 0',
                      fontSize: '0.75rem',
                      color: 'var(--bw-color-text-muted, #B4B8B2)',
                      lineHeight: 1.4,
                    }}
                  >
                    Permits household scheduling tools to view busy/free blocks to avoid plan overlaps.
                    Granting busy-time permission never reveals event titles, private notes, or locations.
                  </p>
                </div>
              </label>
            </div>

            {/* Location Section */}
            <div
              style={{
                padding: '0.9rem',
                borderRadius: '0.75rem',
                border: '1px solid rgba(255,255,255,0.12)',
                marginBottom: '1.25rem',
                display: 'flex',
                flexDirection: 'column',
                gap: '0.65rem',
              }}
            >
              <h3 style={{ margin: 0, fontSize: '0.9375rem', color: 'var(--bw-color-text, #F2F4F1)' }}>
                Location
              </h3>
              <p style={{ margin: 0, fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)', lineHeight: 1.4 }}>
                Used for local weather and air-quality forecasts.
              </p>

              {locationMessage && (
                <div style={{ fontSize: '0.78rem', color: 'var(--bw-color-text, #F2F4F1)' }}>
                  {locationMessage}
                </div>
              )}

              <div style={{ fontSize: '0.8125rem', display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                <span>
                  {userLocation?.device_location_enabled === false
                    ? 'Location disabled'
                    : userLocation?.has_location
                      ? userLocation.source === 'manual_approximate'
                        ? userLocation.label || 'Saved manual location'
                        : 'Saved device location'
                      : 'No location saved'}
                </span>
                {userLocation?.updated_at && userLocation?.has_location && (
                  <span style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                    Updated {new Date(userLocation.updated_at).toLocaleString()}
                  </span>
                )}

                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', marginTop: '0.25rem' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', cursor: 'pointer' }}>
                    <input
                      type="radio"
                      name="bw-location-mode"
                      checked={locationMode === 'auto'}
                      disabled={locationBusy}
                      onChange={() => {
                        setLocationMode('auto')
                        setLocationMessage(null)
                      }}
                    />
                    <span>Automatic (use device location)</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', cursor: 'pointer' }}>
                    <input
                      type="radio"
                      name="bw-location-mode"
                      checked={locationMode === 'manual'}
                      disabled={locationBusy}
                      onChange={() => {
                        setLocationMode('manual')
                        setLocationMessage(null)
                      }}
                    />
                    <span>Manual (enter approximate coordinates)</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', cursor: 'pointer' }}>
                    <input
                      type="radio"
                      name="bw-location-mode"
                      checked={locationMode === 'off'}
                      disabled={locationBusy}
                      onChange={async () => {
                        setLocationMode('off')
                        setLocationBusy(true)
                        setLocationMessage(null)
                        try {
                          const res = await updateMyLocation({ device_location_enabled: false })
                          setUserLocation(res)
                          setLocationMessage('Location disabled and saved location cleared.')
                        } catch (err) {
                          setLocationMessage(err instanceof Error ? err.message : 'Failed to disable location.')
                        } finally {
                          setLocationBusy(false)
                        }
                      }}
                    />
                    <span>Off (do not use saved location)</span>
                  </label>
                </div>

                {locationMode === 'auto' && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginTop: '0.35rem' }}>
                    <button
                      type="button"
                      disabled={locationBusy}
                      style={{
                        padding: '0.42rem 0.85rem',
                        borderRadius: '9999px',
                        border: '1px solid rgba(255, 201, 40, 0.5)',
                        background: 'rgba(255, 201, 40, 0.14)',
                        color: '#FFC928',
                        fontSize: '0.78rem',
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                      onClick={async () => {
                        setLocationBusy(true)
                        setLocationMessage(null)
                        const res = await acquireAndSaveDeviceLocation()
                        if (res.ok && res.location) {
                          setUserLocation(res.location)
                          setLocationMessage('Saved device location updated.')
                        } else {
                          setLocationMessage(res.message || 'Could not acquire device location.')
                        }
                        setLocationBusy(false)
                      }}
                    >
                      {locationBusy ? 'Updating...' : 'Update from device'}
                    </button>
                    {userLocation?.has_location && (
                      <button
                        type="button"
                        disabled={locationBusy}
                        style={{
                          padding: '0.42rem 0.85rem',
                          borderRadius: '9999px',
                          border: '1px solid rgba(248, 113, 113, 0.35)',
                          background: 'transparent',
                          color: '#FCA5A5',
                          fontSize: '0.78rem',
                          cursor: 'pointer',
                        }}
                        onClick={async () => {
                          setLocationBusy(true)
                          setLocationMessage(null)
                          try {
                            const res = await clearMyLocation()
                            setUserLocation(res)
                            setLocationMessage('Saved location removed.')
                          } catch (err) {
                            setLocationMessage(err instanceof Error ? err.message : 'Failed to remove location.')
                          } finally {
                            setLocationBusy(false)
                          }
                        }}
                      >
                        Remove location
                      </button>
                    )}
                  </div>
                )}

                {locationMode === 'manual' && (
                  <div
                    style={{
                      marginTop: '0.45rem',
                      paddingTop: '0.55rem',
                      borderTop: '1px solid rgba(255,255,255,0.08)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.45rem',
                    }}
                  >
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                      <input
                        type="number"
                        step="0.01"
                        min="-90"
                        max="90"
                        placeholder="Latitude (-90 to 90)"
                        aria-label="Manual latitude"
                        value={manualLat}
                        onChange={(e) => setManualLat(e.target.value)}
                        disabled={locationBusy}
                        style={{ flex: '1 1 120px', minWidth: 0, padding: '0.35rem 0.5rem', borderRadius: '0.4rem', border: '1px solid rgba(255,255,255,0.2)', background: 'rgba(0,0,0,0.2)', color: 'inherit' }}
                      />
                      <input
                        type="number"
                        step="0.01"
                        min="-180"
                        max="180"
                        placeholder="Longitude (-180 to 180)"
                        aria-label="Manual longitude"
                        value={manualLon}
                        onChange={(e) => setManualLon(e.target.value)}
                        disabled={locationBusy}
                        style={{ flex: '1 1 120px', minWidth: 0, padding: '0.35rem 0.5rem', borderRadius: '0.4rem', border: '1px solid rgba(255,255,255,0.2)', background: 'rgba(0,0,0,0.2)', color: 'inherit' }}
                      />
                    </div>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
                      <input
                        type="text"
                        maxLength={120}
                        placeholder="Area label (optional)"
                        aria-label="Manual area label"
                        value={manualLabel}
                        onChange={(e) => setManualLabel(e.target.value)}
                        disabled={locationBusy}
                        style={{ flex: '1 1 160px', minWidth: 0, padding: '0.35rem 0.5rem', borderRadius: '0.4rem', border: '1px solid rgba(255,255,255,0.2)', background: 'rgba(0,0,0,0.2)', color: 'inherit' }}
                      />
                      <button
                        type="button"
                        disabled={locationBusy}
                        style={{
                          padding: '0.42rem 0.85rem',
                          borderRadius: '9999px',
                          border: '1px solid rgba(255, 201, 40, 0.5)',
                          background: 'rgba(255, 201, 40, 0.14)',
                          color: '#FFC928',
                          fontSize: '0.78rem',
                          fontWeight: 600,
                          cursor: 'pointer',
                        }}
                        onClick={async () => {
                          const latNum = Number(manualLat)
                          const lonNum = Number(manualLon)
                          if (
                            !Number.isFinite(latNum) ||
                            !Number.isFinite(lonNum) ||
                            latNum < -90 ||
                            latNum > 90 ||
                            lonNum < -180 ||
                            lonNum > 180
                          ) {
                            setLocationMessage('Enter valid latitude (-90 to 90) and longitude (-180 to 180).')
                            return
                          }
                          const lat2 = Math.round(latNum * 100) / 100
                          const lon2 = Math.round(lonNum * 100) / 100
                          setLocationBusy(true)
                          setLocationMessage(null)
                          try {
                            const res = await updateMyLocation({
                              latitude: lat2,
                              longitude: lon2,
                              source: 'manual_approximate',
                              label: manualLabel.trim() || 'Saved manual location',
                              device_location_enabled: true,
                            })
                            setUserLocation(res)
                            setManualLat(lat2.toFixed(2))
                            setManualLon(lon2.toFixed(2))
                            setLocationMessage('Manual location saved.')
                          } catch (err) {
                            setLocationMessage(err instanceof Error ? err.message : 'Failed to save manual location.')
                          } finally {
                            setLocationBusy(false)
                          }
                        }}
                      >
                        {locationBusy ? 'Saving...' : 'Save manual location'}
                      </button>
                      {userLocation?.has_location && (
                        <button
                          type="button"
                          disabled={locationBusy}
                          style={{
                            padding: '0.42rem 0.85rem',
                            borderRadius: '9999px',
                            border: '1px solid rgba(248, 113, 113, 0.35)',
                            background: 'transparent',
                            color: '#FCA5A5',
                            fontSize: '0.78rem',
                            cursor: 'pointer',
                          }}
                          onClick={async () => {
                            setLocationBusy(true)
                            setLocationMessage(null)
                            try {
                              const res = await clearMyLocation()
                              setUserLocation(res)
                              setLocationMessage('Saved location removed.')
                            } catch (err) {
                              setLocationMessage(err instanceof Error ? err.message : 'Failed to remove location.')
                            } finally {
                              setLocationBusy(false)
                            }
                          }}
                        >
                          Remove location
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>

              {(householdLocation?.can_edit || householdLocation?.has_location) && (
                <div style={{ fontSize: '0.8125rem', display: 'flex', flexDirection: 'column', gap: '0.3rem', marginTop: '0.35rem', paddingTop: '0.5rem', borderTop: '1px solid rgba(255,255,255,0.08)' }}>
                  <strong>Household Default Area</strong>
                  <span>
                    {householdLocation?.has_location
                      ? householdLocation.label || 'Saved household area'
                      : 'Not set'}
                  </span>
                  {householdLocation?.can_edit && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', marginTop: '0.2rem' }}>
                      {userLocation?.has_location &&
                        userLocation.approximate_latitude != null &&
                        userLocation.approximate_longitude != null && (
                          <button
                            type="button"
                            disabled={locationBusy}
                            style={{
                              padding: '0.38rem 0.78rem',
                              borderRadius: '9999px',
                              border: '1px solid rgba(255, 255, 255, 0.18)',
                              background: 'rgba(255, 255, 255, 0.06)',
                              color: 'var(--bw-color-text, #F2F4F1)',
                              fontSize: '0.76rem',
                              cursor: 'pointer',
                            }}
                            onClick={async () => {
                              setLocationBusy(true)
                              setLocationMessage(null)
                              try {
                                const res = await updateHouseholdLocation(householdId, {
                                  latitude: userLocation.approximate_latitude!,
                                  longitude: userLocation.approximate_longitude!,
                                  label: 'Household default area',
                                })
                                setHouseholdLocation(res)
                                setLocationMessage('Household default area updated.')
                              } catch (err) {
                                setLocationMessage(
                                  err instanceof Error ? err.message : 'Failed to update household location.'
                                )
                              } finally {
                                setLocationBusy(false)
                              }
                            }}
                          >
                            Use my location as household default
                          </button>
                        )}
                      {householdLocation.has_location && (
                        <button
                          type="button"
                          disabled={locationBusy}
                          style={{
                            padding: '0.38rem 0.78rem',
                            borderRadius: '9999px',
                            border: '1px solid rgba(248, 113, 113, 0.35)',
                            background: 'transparent',
                            color: '#FCA5A5',
                            fontSize: '0.76rem',
                            cursor: 'pointer',
                          }}
                          onClick={async () => {
                            setLocationBusy(true)
                            setLocationMessage(null)
                            try {
                              const res = await clearHouseholdLocation(householdId)
                              setHouseholdLocation(res)
                              setLocationMessage('Household default area removed.')
                            } catch (err) {
                              setLocationMessage(
                                err instanceof Error ? err.message : 'Failed to remove household location.'
                              )
                            } finally {
                              setLocationBusy(false)
                            }
                          }}
                        >
                          Remove household default
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
              <button
                ref={closeBtnRef}
                type="button"
                className="inline-action-btn"
                onClick={onClose}
                disabled={isSaving}
              >
                Close
              </button>
              <button
                type="submit"
                className="submit-btn"
                style={{ width: 'auto', padding: '0.5rem 1rem' }}
                disabled={isSaving}
              >
                {isSaving ? 'Saving...' : 'Save Preferences'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
