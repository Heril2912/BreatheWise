import { useState, useEffect, type FormEvent } from 'react'
import {
  getPrivacyPreferences,
  updatePrivacyPreferences,
  type PrivacyPreferenceResponse,
  type MemberDirectoryEntry,
} from '../../api/households'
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

  const otherMembers = members.filter((m) => !m.is_current_user)

  useEffect(() => {
    let ignore = false
    if (isOpen) {
      getPrivacyPreferences(householdId)
        .then((data) => {
          if (!ignore) {
            setPref(data)
            setVisibility(data.detail_visibility)
            setAllowMatching(data.allow_matching)
            setAllowBusyTime(data.allow_busy_time)
            setSelectedAdults(data.selected_adult_ids || [])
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
      setTimeout(() => {
        setStatusMessage(null)
      }, 3000)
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

            <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
              <button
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
