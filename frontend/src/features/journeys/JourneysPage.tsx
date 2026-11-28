import { useState, useEffect, useMemo, useCallback, type JSX } from 'react'
import {
  type Journey,
  type JourneyMode,
  type CreateJourneyInput,
  type UpdateJourneyInput,
  listJourneys,
  getJourney,
  createJourney,
  updateJourney,
  cancelJourney,
} from '../../api/journeys'
import { FIXTURE_CURRENT_USER, FIXTURE_MEMBERS } from '../../api/planner'
import { ApiError } from '../../api/client'
import { type MemberDirectoryEntry } from '../../api/households'
import { isJourneysMocked } from '../../shared/featureFlags'
import {
  formatTimeInTimeZone,
  formatYmdDisplay,
  formatYmdInTimeZone,
  getMondayOfWeekYmd,
  getTodayYmdInTimeZone,
  shiftYmd,
} from '../../shared/dateTime'
import { HouseholdShell, type SharedHouseholdContext, type SharedUserContext } from '../household/HouseholdShell'
import { Button } from '../../components/Button'
import { JourneyFormModal } from './JourneyFormModal'
import './JourneysPage.css'

interface JourneysPageProps {
  onNavigate: (route: string) => void
  household?: SharedHouseholdContext
  availableHouseholds?: SharedHouseholdContext[]
  onSelectHousehold?: (householdId: string) => void
  currentUser?: SharedUserContext
  members?: MemberDirectoryEntry[]
  onSignOut?: () => void
  isFixture?: boolean
}

// Mode icons rendered as clean inline SVG strokes (no emojis)
function renderModeIcon(mode: JourneyMode): JSX.Element {
  switch (mode) {
    case 'walk':
      return (
        <svg className="bw-journey-svg-icon" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="5" r="2" />
          <path d="M10 22v-6l-2-2 3-5 2 2v4" />
          <path d="M14 13l3 3v6" />
        </svg>
      )
    case 'bike':
      return (
        <svg className="bw-journey-svg-icon" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="5.5" cy="17.5" r="3.5" />
          <circle cx="18.5" cy="17.5" r="3.5" />
          <path d="M15 6a1 1 0 1 0 0-2 1 1 0 0 0 0 2zm-3 11.5L9 8h4l2 4h3" />
        </svg>
      )
    case 'transit':
      return (
        <svg className="bw-journey-svg-icon" viewBox="0 0 24 24" aria-hidden="true">
          <rect x="4" y="3" width="16" height="16" rx="2" />
          <path d="M4 11h16M8 15h.01M16 15h.01M6 19v2M18 19v2" />
        </svg>
      )
    case 'carpool':
      return (
        <svg className="bw-journey-svg-icon" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
      )
    case 'car':
      return (
        <svg className="bw-journey-svg-icon" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.8C2.1 11.1 2 11.5 2 12v4c0 .6.4 1 1 1h2" />
          <circle cx="7" cy="17" r="2" />
          <circle cx="17" cy="17" r="2" />
        </svg>
      )
    default:
      return (
        <svg className="bw-journey-svg-icon" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />
        </svg>
      )
  }
}

export function JourneysPage({
  onNavigate,
  household = { id: 'hh-sharma-123', name: 'Sharma Residence', timezone: 'Asia/Kolkata' },
  availableHouseholds = [],
  onSelectHousehold,
  currentUser = FIXTURE_CURRENT_USER,
  members = [],
  onSignOut,
  isFixture = false,
}: JourneysPageProps) {
  const [weekStartStr, setWeekStartStr] = useState<string>(() =>
    getMondayOfWeekYmd(getTodayYmdInTimeZone(household.timezone))
  )
  const [journeys, setJourneys] = useState<Journey[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [backendUnavailable, setBackendUnavailable] = useState(false)

  // Details panel state
  const [activeJourney, setActiveJourney] = useState<Journey | null>(null)
  const [confirmCancelId, setConfirmCancelId] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  // Add / Edit Modal state
  const [isFormOpen, setIsFormOpen] = useState(false)
  const [editingJourney, setEditingJourney] = useState<Journey | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [staleVersionConflict, setStaleVersionConflict] = useState(false)

  // Member lookup map from real household directory
  const memberMap = useMemo(() => {
    const map = new Map<string, string>()
    if (members.length > 0) {
      members.forEach((m) => map.set(m.user_id, m.display_name))
    } else if (isFixture || isJourneysMocked()) {
      FIXTURE_MEMBERS.forEach((m) => map.set(m.id, m.displayName))
    }
    return map
  }, [members, isFixture])

  // Week display range (e.g. "Nov 23 – Nov 29, 2026")
  const weekRangeFormatted = useMemo(() => {
    const endYmd = shiftYmd(weekStartStr, 6)
    return `${formatYmdDisplay(weekStartStr, false)} – ${formatYmdDisplay(endYmd, true)}`
  }, [weekStartStr])

  // Clear scoped state immediately on household change
  useEffect(() => {
    setJourneys([])
    setActiveJourney(null)
    setError(null)
    setBackendUnavailable(false)
    setIsFormOpen(false)
    setEditingJourney(null)
  }, [household.id])

  // Load journeys for selected week
  const loadJourneys = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    setBackendUnavailable(false)
    try {
      const res = await listJourneys(household.id, weekStartStr, household.timezone)
      setJourneys(res.journeys)
    } catch (err: unknown) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 501)) {
        setBackendUnavailable(true)
      } else {
        setError(err instanceof Error ? err.message : 'Failed to load journeys.')
      }
    } finally {
      setIsLoading(false)
    }
  }, [household.id, weekStartStr, household.timezone])

  useEffect(() => {
    let ignore = false
    setIsLoading(true)
    setError(null)
    setBackendUnavailable(false)
    listJourneys(household.id, weekStartStr, household.timezone)
      .then((res) => {
        if (!ignore) {
          setJourneys(res.journeys)
          setIsLoading(false)
        }
      })
      .catch((err: unknown) => {
        if (!ignore) {
          if (err instanceof ApiError && (err.status === 404 || err.status === 501)) {
            setBackendUnavailable(true)
          } else {
            setError(err instanceof Error ? err.message : 'Failed to load journeys.')
          }
          setIsLoading(false)
        }
      })

    return () => {
      ignore = true
    }
  }, [household.id, weekStartStr, household.timezone])

  // Week switch handlers
  const handlePrevWeek = () => {
    setWeekStartStr((prev) => shiftYmd(prev, -7))
  }

  const handleNextWeek = () => {
    setWeekStartStr((prev) => shiftYmd(prev, 7))
  }

  const handleCurrentWeek = () => {
    setWeekStartStr(getMondayOfWeekYmd(getTodayYmdInTimeZone(household.timezone)))
  }

  // Cancel journey handler with revert on error
  const handleCancel = async (journey: Journey) => {
    setActionError(null)
    const prevJourneys = [...journeys]
    try {
      const updated = await cancelJourney(journey.id, journey.version)
      setJourneys((prev) => prev.map((j) => (j.id === updated.id ? updated : j)))
      setConfirmCancelId(null)
      setActiveJourney(null)
    } catch (err: unknown) {
      setJourneys(prevJourneys)
      setActionError(err instanceof Error ? err.message : 'Failed to cancel journey.')
    }
  }

  // Save journey handler (Add or Edit)
  const handleFormSave = async (
    input: CreateJourneyInput | UpdateJourneyInput,
    isEdit: boolean
  ) => {
    setIsSaving(true)
    setFormError(null)
    setStaleVersionConflict(false)

    try {
      if (isEdit && editingJourney) {
        const updated = await updateJourney(editingJourney.id, input, editingJourney.version)
        setJourneys((prev) => prev.map((j) => (j.id === updated.id ? updated : j)))
        if (activeJourney?.id === updated.id) {
          setActiveJourney(updated)
        }
      } else {
        const created = await createJourney(input as CreateJourneyInput)
        setJourneys((prev) => [...prev, created])
      }
      setIsFormOpen(false)
      setEditingJourney(null)
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Failed to save journey.'
      if (
        message.includes('stale_version') ||
        message.includes('concurrently') ||
        message.includes('Someone else updated')
      ) {
        setStaleVersionConflict(true)
      } else {
        setFormError(message)
      }
    } finally {
      setIsSaving(false)
    }
  }

  // Reload latest journey on conflict while preserving user's modified form values
  const handleReloadLatest = async () => {
    if (!editingJourney) return
    try {
      const latest = await getJourney(editingJourney.id)
      setEditingJourney(latest)
      setStaleVersionConflict(false)
      setFormError(null)
    } catch {
      setFormError('Failed to reload latest journey. Please close and reopen.')
    }
  }

  // Summary counts: only active (not cancelled), non-busy trips the viewer can see
  const modeSummary = useMemo(() => {
    const counts: Record<JourneyMode, number> = {
      walk: 0,
      bike: 0,
      transit: 0,
      carpool: 0,
      car: 0,
      other: 0,
    }

    journeys.forEach((j) => {
      if (!j.isBusy && j.status === 'active') {
        counts[j.mode] = (counts[j.mode] || 0) + 1
      }
    })

    return counts
  }, [journeys])

  // Group journeys by calendar day (Monday through Sunday) in household timezone
  const groupedDays = useMemo(() => {
    const days: { dateStr: string; label: string; trips: Journey[] }[] = []

    for (let i = 0; i < 7; i++) {
      const dateStr = shiftYmd(weekStartStr, i)
      const label = formatYmdDisplay(dateStr, false)

      const dayTrips = journeys.filter((j) => {
        return formatYmdInTimeZone(j.departureTime, household.timezone) === dateStr
      })

      days.push({ dateStr, label, trips: dayTrips })
    }

    return days
  }, [weekStartStr, journeys, household.timezone])

  const formatTime = (iso: string) => formatTimeInTimeZone(iso, household.timezone)

  return (
    <HouseholdShell
      household={household}
      availableHouseholds={availableHouseholds}
      onSelectHousehold={onSelectHousehold}
      currentUser={currentUser}
      members={members}
      onNavigate={onNavigate}
      onSignOut={onSignOut}
      activeNav="journeys"
      isFixture={isFixture}
    >
      <div className="bw-journeys-container">
        {/* Banner with honest plain label and no "//" */}
        <div className="bw-journeys-banner">
          <img
            src="/images/feature-journeys.jpg"
            alt=""
            aria-hidden="true"
            className="bw-journeys-banner-img"
          />
          <div className="bw-journeys-banner-scrim" />
          <div className="bw-journeys-banner-content">
            <span className="bw-journeys-module-tag">
              Sustainable Journeys
            </span>
            <h1 className="bw-journeys-title">Household Trips &amp; Routes</h1>
          </div>
        </div>

        {/* Body */}
        <div className="bw-journeys-body">
          {/* Controls Bar */}
          <div className="bw-journeys-controls">
            <div className="bw-journeys-week-nav">
              <button
                type="button"
                className="bw-journeys-nav-btn"
                onClick={handlePrevWeek}
                aria-label="Previous week"
              >
                ← Prev Week
              </button>
              <button
                type="button"
                className="bw-journeys-nav-btn"
                onClick={handleCurrentWeek}
              >
                Current Week
              </button>
              <button
                type="button"
                className="bw-journeys-nav-btn"
                onClick={handleNextWeek}
                aria-label="Next week"
              >
                Next Week →
              </button>
              <span className="bw-journeys-week-display">{weekRangeFormatted}</span>
            </div>

            <div className="bw-journeys-header-actions">
              {(isJourneysMocked() || isFixture) && (
                <span className="bw-journeys-sample-badge" role="status">
                  <span className="bw-journeys-badge-dot" aria-hidden="true" />
                  Sample data
                </span>
              )}

              <Button
                variant="primary"
                onClick={() => {
                  setEditingJourney(null)
                  setFormError(null)
                  setStaleVersionConflict(false)
                  setIsFormOpen(true)
                }}
              >
                + Log trip
              </Button>
            </div>
          </div>

          {/* Mode Summary Card */}
          <div className="bw-journeys-summary-card">
            <div className="bw-journeys-summary-header">
              <h2 className="bw-journeys-summary-title">
                Your household&apos;s logged trips this week
              </h2>
            </div>
            <div className="bw-journeys-summary-pills">
              <div className="bw-mode-pill">
                {renderModeIcon('walk')}
                <span>Walk:</span>
                <span className="bw-mode-pill-count">{modeSummary.walk}</span>
              </div>
              <div className="bw-mode-pill">
                {renderModeIcon('bike')}
                <span>Bike:</span>
                <span className="bw-mode-pill-count">{modeSummary.bike}</span>
              </div>
              <div className="bw-mode-pill">
                {renderModeIcon('transit')}
                <span>Transit:</span>
                <span className="bw-mode-pill-count">{modeSummary.transit}</span>
              </div>
              <div className="bw-mode-pill">
                {renderModeIcon('carpool')}
                <span>Carpool:</span>
                <span className="bw-mode-pill-count">{modeSummary.carpool}</span>
              </div>
              <div className="bw-mode-pill">
                {renderModeIcon('car')}
                <span>Car:</span>
                <span className="bw-mode-pill-count">{modeSummary.car}</span>
              </div>
              {modeSummary.other > 0 && (
                <div className="bw-mode-pill">
                  {renderModeIcon('other')}
                  <span>Other:</span>
                  <span className="bw-mode-pill-count">{modeSummary.other}</span>
                </div>
              )}
            </div>
          </div>

          {/* Week Days List */}
          {isLoading ? (
            <div className="bw-planner-loading">Loading household trips…</div>
          ) : backendUnavailable ? (
            <div className="bw-planner-empty">
              <p style={{ color: 'var(--bw-color-text, #F2F4F1)', maxWidth: '560px', margin: '0 auto 0.5rem' }}>
                Weekly trip logging endpoints (<code>/api/v1/households/…/journeys</code>) are not connected on this server yet.
              </p>
              <p style={{ color: 'var(--bw-color-text-muted, #B4B8B2)', fontSize: '0.875rem', maxWidth: '560px', margin: '0 auto' }}>
                No synthetic trips are shown in live mode{import.meta.env.DEV ? '; pass ?fixture=1 in development to inspect the sample layout' : ''}.
              </p>
            </div>
          ) : error ? (
            <div className="bw-planner-empty">
              <p style={{ color: '#FF8A8A' }}>{error}</p>
              <Button variant="secondary" onClick={loadJourneys}>
                Retry
              </Button>
            </div>
          ) : journeys.length === 0 ? (
            <div className="bw-planner-empty">
              <span className="bw-planner-empty-icon" aria-hidden="true">🚲</span>
              <p>No trips logged for this week.</p>
              <Button
                variant="secondary"
                onClick={() => {
                  setEditingJourney(null)
                  setFormError(null)
                  setStaleVersionConflict(false)
                  setIsFormOpen(true)
                }}
              >
                Log your first trip
              </Button>
            </div>
          ) : (
            <div className="bw-journeys-days-list">
              {groupedDays.map((day) => (
                <div key={day.dateStr} className="bw-journey-day-group">
                  <div className="bw-journey-day-header">
                    <span className="bw-journey-day-date">{day.label}</span>
                    <span className="bw-journey-day-count">
                      {day.trips.length} {day.trips.length === 1 ? 'trip' : 'trips'}
                    </span>
                  </div>

                  <div className="bw-journey-day-trips">
                    {day.trips.length === 0 ? (
                      <p style={{ margin: 0, fontSize: '0.8125rem', color: 'var(--bw-color-text-muted)' }}>
                        No trips logged for this day.
                      </p>
                    ) : (
                      day.trips.map((journey) => {
                        const isBusy = journey.isBusy

                        return (
                          <button
                            key={journey.id}
                            type="button"
                            className={`bw-journey-card ${isBusy ? 'card-busy' : ''}`}
                            onClick={() => setActiveJourney(journey)}
                            aria-label={
                              isBusy
                                ? `Busy trip block at ${formatTime(journey.departureTime)}`
                                : `${journey.title}, ${journey.mode} trip from ${journey.origin} to ${journey.destination}`
                            }
                          >
                            <div className="bw-journey-card-header">
                              <div className="bw-journey-mode-badge">
                                {isBusy ? (
                                  <span>Private</span>
                                ) : (
                                  <>
                                    {renderModeIcon(journey.mode)}
                                    <span>{journey.mode}</span>
                                  </>
                                )}
                              </div>
                              <span className="bw-journey-time-tag">
                                {formatTime(journey.departureTime)}
                              </span>
                            </div>

                            <div className="bw-journey-card-body">
                              <h3 className="bw-journey-card-title">{journey.title}</h3>

                              {!isBusy && (
                                <>
                                  <div className="bw-journey-route-line">
                                    <span className="bw-journey-place">{journey.origin}</span>
                                    <span className="bw-journey-arrow" aria-hidden="true">→</span>
                                    <span className="bw-journey-place">{journey.destination}</span>
                                    {journey.distanceKm !== undefined && (
                                      <span className="bw-journey-dist">
                                        {journey.distanceKm} km
                                      </span>
                                    )}
                                  </div>

                                  <div className="bw-journey-unverified-tag">
                                    <span aria-hidden="true">ℹ</span>
                                    <span>Route not verified (entered manually)</span>
                                  </div>

                                  {journey.mode === 'car' && (
                                    <div className="bw-journey-car-hint" role="note">
                                      <span aria-hidden="true">🌱</span>
                                      <span>
                                        Lower-emission options: consider walking, cycling, transit or carpooling when feasible.
                                      </span>
                                    </div>
                                  )}
                                </>
                              )}
                            </div>
                          </button>
                        )
                      })
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Details Panel */}
        {activeJourney && (
          <div
            className="bw-details-overlay"
            role="dialog"
            aria-modal="true"
            aria-labelledby="journey-details-title"
            onClick={(e) => {
              if (e.target === e.currentTarget) {
                setActiveJourney(null)
                setConfirmCancelId(null)
              }
            }}
          >
            <div className="bw-journey-details-panel">
              <div className="bw-details-header">
                <div>
                  <span className="bw-details-label">
                    {activeJourney.isBusy ? 'Calendar Block' : 'Trip Details'}
                  </span>
                  <h2 id="journey-details-title" className="bw-details-title">
                    {activeJourney.title}
                  </h2>
                </div>
                <button
                  type="button"
                  className="bw-details-close-btn"
                  onClick={() => {
                    setActiveJourney(null)
                    setConfirmCancelId(null)
                  }}
                  aria-label="Close"
                >
                  ✕
                </button>
              </div>

              {actionError && (
                <div style={{ color: '#FF8A8A', marginBottom: '16px', fontSize: '0.875rem' }}>
                  {actionError}
                </div>
              )}

              {activeJourney.isBusy ? (
                <div className="bw-details-body">
                  <p style={{ color: 'var(--bw-color-text-muted)', fontSize: '0.9375rem' }}>
                    Busy, details hidden.
                  </p>
                  <p style={{ color: 'var(--bw-color-text-muted)', fontSize: '0.8125rem' }}>
                    This trip was marked private by another household member.
                  </p>
                </div>
              ) : (
                <div className="bw-details-body">
                  <div className="bw-details-grid">
                    <div className="bw-details-section">
                      <span className="bw-details-label">Departure Time</span>
                      <div className="bw-details-value">{formatTime(activeJourney.departureTime)}</div>
                    </div>

                    <div className="bw-details-section">
                      <span className="bw-details-label">Mode</span>
                      <div className="bw-details-value" style={{ textTransform: 'capitalize' }}>
                        {activeJourney.mode}
                      </div>
                    </div>
                  </div>

                  <div className="bw-details-section">
                    <span className="bw-details-label">Route</span>
                    <div className="bw-details-value">
                      {activeJourney.origin} → {activeJourney.destination}
                    </div>
                    {activeJourney.distanceKm !== undefined && (
                      <div style={{ fontSize: '0.8125rem', color: 'var(--bw-color-text-muted)', marginTop: '2px' }}>
                        Entered distance: {activeJourney.distanceKm} km
                      </div>
                    )}
                  </div>

                  <div className="bw-details-section">
                    <span className="bw-details-label">Verification Status</span>
                    <div className="bw-details-value" style={{ fontSize: '0.8125rem', color: '#FFC928' }}>
                      Route not verified (entered manually)
                    </div>
                  </div>

                  {activeJourney.notes && (
                    <div className="bw-details-section">
                      <span className="bw-details-label">Notes</span>
                      <div className="bw-details-value">{activeJourney.notes}</div>
                    </div>
                  )}

                  <div className="bw-details-section">
                    <span className="bw-details-label">Logged By</span>
                    <div className="bw-details-value">
                      {activeJourney.ownerId ? memberMap.get(activeJourney.ownerId) || 'Member' : 'Member'}
                    </div>
                  </div>

                  {activeJourney.mode === 'car' && (
                    <div className="bw-journey-car-hint">
                      <span>🌱</span>
                      <span>
                        Lower-emission options: consider walking, cycling, transit or carpooling when feasible.
                      </span>
                    </div>
                  )}

                  {/* Actions */}
                  {activeJourney.status === 'active' && (
                    <div className="bw-details-actions">
                      <div className="bw-details-secondary-actions" style={{ width: '100%' }}>
                        <button
                          type="button"
                          className="bw-details-btn-edit"
                          onClick={() => {
                            setEditingJourney(activeJourney)
                            setFormError(null)
                            setStaleVersionConflict(false)
                            setIsFormOpen(true)
                          }}
                        >
                          Edit
                        </button>

                        {confirmCancelId === activeJourney.id ? (
                          <button
                            type="button"
                            className="bw-details-btn-cancel"
                            style={{ backgroundColor: 'rgba(255, 138, 138, 0.2)' }}
                            onClick={() => handleCancel(activeJourney)}
                          >
                            Confirm Cancel?
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="bw-details-btn-cancel"
                            onClick={() => setConfirmCancelId(activeJourney.id)}
                          >
                            Cancel trip
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Add / Edit Form Modal */}
        <JourneyFormModal
          isOpen={isFormOpen}
          onClose={() => {
            setIsFormOpen(false)
            setEditingJourney(null)
            setFormError(null)
            setStaleVersionConflict(false)
          }}
          onSave={handleFormSave}
          initialJourney={editingJourney}
          householdId={household.id}
          householdTimezone={household.timezone}
          currentUserId={currentUser.id}
          members={members}
          isFixture={isFixture || isJourneysMocked()}
          isSaving={isSaving}
          error={formError}
          staleVersionConflict={staleVersionConflict}
          onReloadLatest={handleReloadLatest}
        />
      </div>
    </HouseholdShell>
  )
}
