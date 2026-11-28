import { useState, useEffect, useCallback, useMemo } from 'react'
import {
  type HomeAirAction,
  type HomeAirActionStatus,
  type HomeAirFilter,
  type StarterIdea,
  type CreateHomeAirActionInput,
  type UpdateHomeAirActionInput,
  type CreateHomeAirFilterInput,
  type UpdateHomeAirFilterInput,
  listHomeAirActions,
  getHomeAirAction,
  createHomeAirAction,
  updateHomeAirAction,
  archiveHomeAirAction,
  listHomeAirFilters,
  getHomeAirFilter,
  createHomeAirFilter,
  updateHomeAirFilter,
  archiveHomeAirFilter,
  calculateFilterStatus,
  STARTER_IDEAS,
} from '../../api/homeAir'
import { FIXTURE_MEMBERS } from '../../api/planner'
import { ApiError } from '../../api/client'
import { type MemberDirectoryEntry } from '../../api/households'
import { isHomeAirMocked } from '../../shared/featureFlags'
import { HouseholdShell, type SharedHouseholdContext, type SharedUserContext } from '../household/HouseholdShell'
import { notifyHomeAirChanged } from '../navigation/homeAirCounts'
import { Button } from '../../components/Button'
import { ActionFormModal } from './ActionFormModal'
import { FilterFormModal } from './FilterFormModal'
import './HomeAirPage.css'

interface HomeAirPageProps {
  onNavigate: (route: string) => void
  household?: SharedHouseholdContext
  availableHouseholds?: SharedHouseholdContext[]
  onSelectHousehold?: (householdId: string) => void
  currentUser?: SharedUserContext
  members?: MemberDirectoryEntry[]
  onSignOut?: () => void
  isFixture?: boolean
}

export function HomeAirPage({
  onNavigate,
  household = { id: 'hh-sharma-123', name: 'Sharma Residence', timezone: 'Asia/Kolkata' },
  availableHouseholds = [],
  onSelectHousehold,
  currentUser = { id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' },
  members = [],
  onSignOut,
  isFixture = false,
}: HomeAirPageProps) {
  const [actions, setActions] = useState<HomeAirAction[]>([])
  const [filters, setFilters] = useState<HomeAirFilter[]>([])
  const [isLoading, setIsLoading] = useState<boolean>(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [backendUnavailable, setBackendUnavailable] = useState<boolean>(false)
  const [actionError, setActionError] = useState<string | null>(null)

  // Action form state
  const [isActionModalOpen, setIsActionModalOpen] = useState<boolean>(false)
  const [editingAction, setEditingAction] = useState<HomeAirAction | null>(null)
  const [isSavingAction, setIsSavingAction] = useState<boolean>(false)
  const [actionFormError, setActionFormError] = useState<string | null>(null)
  const [actionStaleConflict, setActionStaleConflict] = useState<boolean>(false)

  // Filter form state
  const [isFilterModalOpen, setIsFilterModalOpen] = useState<boolean>(false)
  const [editingFilter, setEditingFilter] = useState<HomeAirFilter | null>(null)
  const [isSavingFilter, setIsSavingFilter] = useState<boolean>(false)
  const [filterFormError, setFilterFormError] = useState<string | null>(null)
  const [filterStaleConflict, setFilterStaleConflict] = useState<boolean>(false)

  // Archive confirmation state
  const [confirmArchiveItem, setConfirmArchiveItem] = useState<
    | { type: 'action'; item: HomeAirAction }
    | { type: 'filter'; item: HomeAirFilter }
    | null
  >(null)
  const [isArchiving, setIsArchiving] = useState<boolean>(false)

  // Clear household-scoped state immediately when switching households
  useEffect(() => {
    setActions([])
    setFilters([])
    setLoadError(null)
    setBackendUnavailable(false)
    setActionError(null)
    setConfirmArchiveItem(null)
    setEditingAction(null)
    setEditingFilter(null)
    setIsActionModalOpen(false)
    setIsFilterModalOpen(false)
  }, [household.id])

  // Load actions and filters
  const loadData = useCallback(async () => {
    setIsLoading(true)
    setLoadError(null)
    setBackendUnavailable(false)
    const targetHouseholdId = household.id
    try {
      const [fetchedActions, fetchedFilters] = await Promise.all([
        listHomeAirActions(targetHouseholdId),
        listHomeAirFilters(targetHouseholdId),
      ])
      setActions(fetchedActions)
      setFilters(fetchedFilters)
      notifyHomeAirChanged(targetHouseholdId)
    } catch (err: unknown) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 501)) {
        setBackendUnavailable(true)
      } else {
        setLoadError(err instanceof Error ? err.message : 'Failed to load Home Air data.')
      }
    } finally {
      setIsLoading(false)
    }
  }, [household.id])

  useEffect(() => {
    let ignore = false
    const targetHouseholdId = household.id
    setIsLoading(true)
    setLoadError(null)
    setBackendUnavailable(false)

    Promise.all([
      listHomeAirActions(targetHouseholdId),
      listHomeAirFilters(targetHouseholdId),
    ])
      .then(([fetchedActions, fetchedFilters]) => {
        if (ignore) return
        setActions(fetchedActions)
        setFilters(fetchedFilters)
        setIsLoading(false)
        notifyHomeAirChanged(targetHouseholdId)
      })
      .catch((err: unknown) => {
        if (ignore) return
        if (err instanceof ApiError && (err.status === 404 || err.status === 501)) {
          setBackendUnavailable(true)
        } else {
          setLoadError(err instanceof Error ? err.message : 'Failed to load Home Air data.')
        }
        setIsLoading(false)
      })

    return () => {
      ignore = true
    }
  }, [household.id])

  // Scroll to section based on URL hash (e.g. #actions-heading or #filters-heading)
  useEffect(() => {
    if (!isLoading && typeof window !== 'undefined' && window.location.hash) {
      const id = window.location.hash.replace('#', '')
      const el = document.getElementById(id)
      if (el) {
        // slight timeout to allow layout to settle
        setTimeout(() => {
          el.scrollIntoView({ behavior: 'smooth' })
          el.focus({ preventScroll: true })
        }, 100)
      }
    }
  }, [isLoading])

  // Get member name helper
  const getMemberName = (memberId?: string | null): string => {
    if (!memberId) return 'Unassigned'
    if (memberId === currentUser.id) return `${currentUser.displayName} (You)`
    const liveMember = members.find((m) => m.user_id === memberId)
    if (liveMember) return liveMember.display_name
    if (isFixture || isHomeAirMocked()) {
      const found = FIXTURE_MEMBERS.find((m) => m.id === memberId)
      if (found) return found.displayName
    }
    return 'Household member'
  }

  // Active action titles set for exact duplicate prevention
  const activeActionTitlesLower = useMemo(() => {
    return new Set(actions.map((a) => a.title.trim().toLowerCase()))
  }, [actions])

  // ==========================================
  // ACTION HANDLERS
  // ==========================================

  const handleOpenAddAction = () => {
    setEditingAction(null)
    setActionFormError(null)
    setActionStaleConflict(false)
    setIsActionModalOpen(true)
  }

  const handleOpenEditAction = (action: HomeAirAction) => {
    setEditingAction(action)
    setActionFormError(null)
    setActionStaleConflict(false)
    setIsActionModalOpen(true)
  }

  const handleSaveAction = async (
    input: CreateHomeAirActionInput | UpdateHomeAirActionInput,
    isEdit: boolean
  ) => {
    setIsSavingAction(true)
    setActionFormError(null)
    setActionStaleConflict(false)

    try {
      if (isEdit && editingAction) {
        const updated = await updateHomeAirAction(
          editingAction.id,
          editingAction.version,
          input as UpdateHomeAirActionInput
        )
        setActions((prev) => prev.map((a) => (a.id === updated.id ? updated : a)))
      } else {
        const created = await createHomeAirAction(input as CreateHomeAirActionInput)
        setActions((prev) => [created, ...prev])
      }
      setIsActionModalOpen(false)
      setEditingAction(null)
      notifyHomeAirChanged()
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to save action'
      if (
        msg.includes('stale_version') ||
        msg.includes('Someone else updated') ||
        msg.includes('concurrently')
      ) {
        setActionStaleConflict(true)
      } else {
        setActionFormError(msg)
      }
    } finally {
      setIsSavingAction(false)
    }
  }

  const handleReloadLatestAction = async () => {
    if (!editingAction) return
    try {
      const latest = await getHomeAirAction(editingAction.id)
      setEditingAction(latest)
      setActions((prev) => prev.map((a) => (a.id === latest.id ? latest : a)))
      setActionStaleConflict(false)
    } catch (err: unknown) {
      setActionFormError(err instanceof Error ? err.message : 'Failed to reload latest action.')
    }
  }

  // Quick status change handler with optimistic update and revert on error
  const handleQuickStatusChange = async (
    action: HomeAirAction,
    newStatus: HomeAirActionStatus
  ) => {
    if (action.status === newStatus) return
    setActionError(null)
    const prevActions = [...actions]

    // Optimistic update
    setActions((prev) =>
      prev.map((a) =>
        a.id === action.id ? { ...a, status: newStatus, version: a.version + 1 } : a
      )
    )

    try {
      const updated = await updateHomeAirAction(action.id, action.version, {
        status: newStatus,
      })
      setActions((prev) => prev.map((a) => (a.id === updated.id ? updated : a)))
      notifyHomeAirChanged()
    } catch (err: unknown) {
      setActions(prevActions)
      setActionError(err instanceof Error ? err.message : 'Failed to update action status.')
    }
  }

  // Add starter idea handler (prevents duplicate)
  const handleAddStarterIdea = async (idea: StarterIdea) => {
    if (activeActionTitlesLower.has(idea.title.trim().toLowerCase())) {
      return
    }
    setActionError(null)
    try {
      const created = await createHomeAirAction({
        householdId: household.id,
        title: idea.title,
        status: 'todo',
        room: idea.room,
        ownerId: currentUser.id,
        notes: idea.notes,
      })
      setActions((prev) => [created, ...prev])
      notifyHomeAirChanged()
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : 'Failed to add starter action.')
    }
  }

  // ==========================================
  // FILTER HANDLERS
  // ==========================================

  const handleOpenAddFilter = () => {
    setEditingFilter(null)
    setFilterFormError(null)
    setFilterStaleConflict(false)
    setIsFilterModalOpen(true)
  }

  const handleOpenEditFilter = (filter: HomeAirFilter) => {
    setEditingFilter(filter)
    setFilterFormError(null)
    setFilterStaleConflict(false)
    setIsFilterModalOpen(true)
  }

  const handleSaveFilter = async (
    input: CreateHomeAirFilterInput | UpdateHomeAirFilterInput,
    isEdit: boolean
  ) => {
    setIsSavingFilter(true)
    setFilterFormError(null)
    setFilterStaleConflict(false)

    try {
      if (isEdit && editingFilter) {
        const updated = await updateHomeAirFilter(
          editingFilter.id,
          editingFilter.version,
          input as UpdateHomeAirFilterInput
        )
        setFilters((prev) => prev.map((f) => (f.id === updated.id ? updated : f)))
      } else {
        const created = await createHomeAirFilter(input as CreateHomeAirFilterInput)
        setFilters((prev) => [created, ...prev])
      }
      setIsFilterModalOpen(false)
      setEditingFilter(null)
      notifyHomeAirChanged()
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to save filter schedule'
      if (
        msg.includes('stale_version') ||
        msg.includes('Someone else updated') ||
        msg.includes('concurrently')
      ) {
        setFilterStaleConflict(true)
      } else {
        setFilterFormError(msg)
      }
    } finally {
      setIsSavingFilter(false)
    }
  }

  const handleReloadLatestFilter = async () => {
    if (!editingFilter) return
    try {
      const latest = await getHomeAirFilter(editingFilter.id)
      setEditingFilter(latest)
      setFilters((prev) => prev.map((f) => (f.id === latest.id ? latest : f)))
      setFilterStaleConflict(false)
    } catch (err: unknown) {
      setFilterFormError(err instanceof Error ? err.message : 'Failed to reload latest filter.')
    }
  }

  // ==========================================
  // ARCHIVE HANDLERS
  // ==========================================

  const handleConfirmArchive = async () => {
    if (!confirmArchiveItem) return
    setIsArchiving(true)
    setActionError(null)

    try {
      if (confirmArchiveItem.type === 'action') {
        const act = confirmArchiveItem.item as HomeAirAction
        await archiveHomeAirAction(act.id, act.version)
        setActions((prev) => prev.filter((a) => a.id !== act.id))
      } else {
        const flt = confirmArchiveItem.item as HomeAirFilter
        await archiveHomeAirFilter(flt.id, flt.version)
        setFilters((prev) => prev.filter((f) => f.id !== flt.id))
      }
      setConfirmArchiveItem(null)
      notifyHomeAirChanged()
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : 'Failed to archive item.')
    } finally {
      setIsArchiving(false)
    }
  }

  const showSampleBadge = isHomeAirMocked() || isFixture

  return (
    <HouseholdShell
      household={household}
      availableHouseholds={availableHouseholds}
      onSelectHousehold={onSelectHousehold}
      currentUser={currentUser}
      members={members}
      onNavigate={onNavigate}
      onSignOut={onSignOut}
      activeNav="home-air"
      isFixture={isFixture}
      fixtureNoticeText="Development inspection: Viewing with synthetic fixture data. Excluded from production builds."
    >
      <div className="bw-homeair-page">
        {/* Header */}
        <header className="bw-homeair-header">
          <div className="bw-homeair-title-area">
            <h1 className="bw-homeair-heading">
              Home Air <span className="bw-homeair-heading-accent">Action Plan</span>
            </h1>
            <p className="bw-homeair-subtitle">
              Household indoor air actions and equipment filter schedules. No sensors required.
            </p>
          </div>
          {showSampleBadge && (
            <div className="bw-homeair-sample-badge" role="status">
              Sample data
            </div>
          )}
        </header>

        {/* Outdoor Air Reference Card */}
        <div className="bw-homeair-outdoor-card">
          <div className="bw-homeair-outdoor-info">
            <svg
              className="bw-homeair-outdoor-icon"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" />
            </svg>
            <div className="bw-homeair-outdoor-text">
              <h3>Check today's outdoor air before opening windows</h3>
              <p>Official regional observations from the U.S. EPA AirNow partnership.</p>
            </div>
          </div>
          <a
            href="https://www.airnow.gov"
            target="_blank"
            rel="noopener noreferrer"
            className="bw-homeair-outdoor-link"
          >
            Open AirNow.gov
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
              <polyline points="15 3 21 3 21 9" />
              <line x1="10" y1="14" x2="21" y2="3" />
            </svg>
          </a>
        </div>

        {/* Backend Unavailable Notice (Honest Live Mode) */}
        {backendUnavailable && (
          <div className="bw-homeair-error-banner" role="status">
            <span>
              Home Air backend endpoints (<code>/api/v1/households/…/home-air/actions</code> and <code>/filters</code>) are not connected on this server yet. Use the AirNow outdoor air link or EPA starter guidance below{import.meta.env.DEV ? ', or open ?fixture=1 in dev mode to preview sample records' : ''}.
            </span>
          </div>
        )}

        {/* Error Banners */}
        {loadError && (
          <div className="bw-homeair-error-banner" role="alert">
            <span>{loadError}</span>
            <button
              type="button"
              onClick={loadData}
              style={{
                background: 'transparent',
                border: 'none',
                color: '#FF8A8A',
                cursor: 'pointer',
                textDecoration: 'underline',
              }}
            >
              Retry
            </button>
          </div>
        )}

        {actionError && (
          <div className="bw-homeair-error-banner" role="alert">
            <span>{actionError}</span>
            <button
              type="button"
              onClick={() => setActionError(null)}
              style={{
                background: 'transparent',
                border: 'none',
                color: '#FF8A8A',
                cursor: 'pointer',
              }}
            >
              ✕
            </button>
          </div>
        )}

        {/* Main Grid Layout */}
        <div className="bw-homeair-grid">
          {/* Left Column: Action Plan */}
          <section className="bw-homeair-card" aria-labelledby="actions-heading">
            <div className="bw-homeair-card-header">
              <h2 id="actions-heading" className="bw-homeair-card-title">
                Action Plan
                <span className="bw-homeair-count-pill">{actions.length}</span>
              </h2>
              <Button variant="primary" onClick={handleOpenAddAction}>
                + Add action
              </Button>
            </div>

            {/* Starter Ideas Panel */}
            <div className="bw-homeair-starter-box">
              <h3 className="bw-homeair-starter-box-title">Starter ideas</h3>
              <p className="bw-homeair-starter-box-sub">
                Evidence-backed household practices you can pick from to start your plan.
              </p>
              <div className="bw-homeair-starter-list">
                {STARTER_IDEAS.map((idea) => {
                  const isAdded = activeActionTitlesLower.has(idea.title.trim().toLowerCase())
                  return (
                    <div key={idea.id} className="bw-homeair-starter-item">
                      <div className="bw-homeair-starter-info">
                        <span className="bw-homeair-starter-text">{idea.title}</span>
                        {idea.room && <span className="bw-homeair-starter-room">{idea.room}</span>}
                      </div>
                      <button
                        type="button"
                        className="bw-homeair-starter-add-btn"
                        onClick={() => handleAddStarterIdea(idea)}
                        disabled={isAdded}
                        title={isAdded ? 'Already active in your plan' : 'Add to action plan'}
                      >
                        {isAdded ? 'Added' : '+ Add'}
                      </button>
                    </div>
                  )
                })}
              </div>
              <p className="bw-homeair-starter-disclaimer">
                <span>General guidance, not medical advice. Learn more:</span>
                <a
                  href="https://www.epa.gov/indoor-air-quality-iaq"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  US EPA indoor air quality
                </a>
              </p>
            </div>

            {/* Actions List */}
            {isLoading ? (
              <div className="bw-homeair-loading-state">Loading action plan...</div>
            ) : actions.length === 0 ? (
              <div className="bw-homeair-empty-state">
                No active actions yet. Add an action or pick from starter ideas above.
              </div>
            ) : (
              <div className="bw-homeair-action-list">
                {actions.map((action) => (
                  <div key={action.id} className="bw-homeair-action-item">
                    <div className="bw-homeair-action-item-header">
                      <div className="bw-homeair-action-title-area">
                        <div>
                          <h4 className="bw-homeair-action-title">{action.title}</h4>
                          <div className="bw-homeair-action-meta">
                            {action.room && (
                              <span className="bw-homeair-action-meta-badge">📍 {action.room}</span>
                            )}
                            <span>👤 {getMemberName(action.ownerId)}</span>
                          </div>
                        </div>
                      </div>

                      {/* Quick status selector */}
                      <div
                        className="bw-homeair-quick-status"
                        role="group"
                        aria-label={`Status for ${action.title}`}
                      >
                        <button
                          type="button"
                          className={`bw-homeair-status-btn ${
                            action.status === 'todo' ? 'active-todo' : ''
                          }`}
                          onClick={() => handleQuickStatusChange(action, 'todo')}
                        >
                          To Do
                        </button>
                        <button
                          type="button"
                          className={`bw-homeair-status-btn ${
                            action.status === 'doing' ? 'active-doing' : ''
                          }`}
                          onClick={() => handleQuickStatusChange(action, 'doing')}
                        >
                          Doing
                        </button>
                        <button
                          type="button"
                          className={`bw-homeair-status-btn ${
                            action.status === 'done' ? 'active-done' : ''
                          }`}
                          onClick={() => handleQuickStatusChange(action, 'done')}
                        >
                          Done
                        </button>
                      </div>
                    </div>

                    {action.notes && <p className="bw-homeair-action-notes">{action.notes}</p>}

                    <div className="bw-homeair-item-actions">
                      <button
                        type="button"
                        className="bw-homeair-btn-link"
                        onClick={() => handleOpenEditAction(action)}
                      >
                        Edit
                      </button>
                      <span>•</span>
                      <button
                        type="button"
                        className="bw-homeair-btn-link bw-homeair-btn-link-archive"
                        onClick={() => setConfirmArchiveItem({ type: 'action', item: action })}
                      >
                        Archive
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Right Column: Filter Tracker */}
          <section className="bw-homeair-card" aria-labelledby="filters-heading">
            <div className="bw-homeair-card-header">
              <h2 id="filters-heading" className="bw-homeair-card-title">
                Filter Tracker
                <span className="bw-homeair-count-pill">{filters.length}</span>
              </h2>
              <Button variant="primary" onClick={handleOpenAddFilter}>
                + Add filter
              </Button>
            </div>

            {isLoading ? (
              <div className="bw-homeair-loading-state">Loading filter schedule...</div>
            ) : filters.length === 0 ? (
              <div className="bw-homeair-empty-state">
                No filter entries tracked. Log your HVAC and purifier filter schedules.
              </div>
            ) : (
              <div className="bw-homeair-filter-list">
                {filters.map((filter) => {
                  const statusInfo = calculateFilterStatus(filter.installedDate, filter.intervalDays)
                  return (
                    <div key={filter.id} className="bw-homeair-filter-item">
                      <div className="bw-homeair-filter-header">
                        <div>
                          <h4 className="bw-homeair-filter-location">{filter.location}</h4>
                          <div className="bw-homeair-filter-dates">
                            <div className="bw-homeair-filter-due-row">
                              <span>Next replacement due: {statusInfo.nextDueDate}</span>
                              {statusInfo.status === 'overdue' && (
                                <span className="bw-homeair-due-badge bw-homeair-due-overdue">
                                  Overdue
                                </span>
                              )}
                              {statusInfo.status === 'due_soon' && (
                                <span className="bw-homeair-due-badge bw-homeair-due-soon">
                                  Due soon
                                </span>
                              )}
                              {statusInfo.status === 'ok' && (
                                <span className="bw-homeair-due-badge bw-homeair-due-ok">
                                  Up to date
                                </span>
                              )}
                            </div>
                            <span className="bw-homeair-filter-meta">
                              Installed: {filter.installedDate} (every {filter.intervalDays} days)
                            </span>
                          </div>
                        </div>
                      </div>

                      {filter.notes && <p className="bw-homeair-action-notes">{filter.notes}</p>}

                      <div className="bw-homeair-item-actions">
                        <button
                          type="button"
                          className="bw-homeair-btn-link"
                          onClick={() => handleOpenEditFilter(filter)}
                        >
                          Edit
                        </button>
                        <span>•</span>
                        <button
                          type="button"
                          className="bw-homeair-btn-link bw-homeair-btn-link-archive"
                          onClick={() => setConfirmArchiveItem({ type: 'filter', item: filter })}
                        >
                          Archive
                        </button>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </section>
        </div>

        {/* Action Form Modal */}
        {isActionModalOpen && (
          <ActionFormModal
            isOpen={isActionModalOpen}
            onClose={() => {
              setIsActionModalOpen(false)
              setEditingAction(null)
            }}
            onSave={handleSaveAction}
            initialAction={editingAction}
            householdId={household.id}
            currentUserId={currentUser.id}
            members={members}
            isFixture={isFixture || isHomeAirMocked()}
            isSaving={isSavingAction}
            error={actionFormError}
            staleVersionConflict={actionStaleConflict}
            onReloadLatest={handleReloadLatestAction}
          />
        )}

        {/* Filter Form Modal */}
        {isFilterModalOpen && (
          <FilterFormModal
            isOpen={isFilterModalOpen}
            onClose={() => {
              setIsFilterModalOpen(false)
              setEditingFilter(null)
            }}
            onSave={handleSaveFilter}
            initialFilter={editingFilter}
            householdId={household.id}
            isSaving={isSavingFilter}
            error={filterFormError}
            staleVersionConflict={filterStaleConflict}
            onReloadLatest={handleReloadLatestFilter}
          />
        )}

        {/* Archive Confirmation Dialog */}
        {confirmArchiveItem && (
          <div
            className="bw-confirm-overlay"
            role="dialog"
            aria-modal="true"
            aria-labelledby="confirm-archive-title"
          >
            <div className="bw-confirm-card">
              <h3 id="confirm-archive-title" className="bw-confirm-title">
                {confirmArchiveItem.type === 'action'
                  ? 'Archive Action'
                  : 'Archive Filter Schedule'}
              </h3>
              <p className="bw-confirm-desc">
                {confirmArchiveItem.type === 'action'
                  ? `Are you sure you want to archive "${
                      (confirmArchiveItem.item as HomeAirAction).title
                    }"? It will be removed from your active action plan.`
                  : `Are you sure you want to archive the schedule for "${
                      (confirmArchiveItem.item as HomeAirFilter).location
                    }"? It will no longer show in your active filter tracker.`}
              </p>
              <div className="bw-confirm-actions">
                <Button
                  variant="secondary"
                  onClick={() => setConfirmArchiveItem(null)}
                  disabled={isArchiving}
                >
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  onClick={handleConfirmArchive}
                  disabled={isArchiving}
                >
                  {isArchiving ? 'Archiving...' : 'Archive'}
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </HouseholdShell>
  )
}
