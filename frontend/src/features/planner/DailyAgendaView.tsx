import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  cancelActivity as cancelLiveActivity,
  createActivity as createLiveActivity,
  fetchActivitiesList,
  fetchActivityDetail,
  manualCompleteActivity,
  manualReopenActivity,
  permanentDeleteActivities,
  updateActivity as updateLiveActivity,
  type SavedActivity,
} from '../../api/assistant'
import { ApiError } from '../../api/client'
import {
  getChildProfiles,
  type ChildProfileSummary,
} from '../../api/households'
import {
  formatTimeInTimeZone,
  formatYmdDisplay,
  formatYmdInTimeZone,
  getTodayYmdInTimeZone,
  isValidYmd,
  shiftYmd,
} from '../../shared/dateTime'
import {
  HouseholdShell,
  type SharedHouseholdContext,
  type SharedUserContext,
} from '../household/HouseholdShell'
import { ActivityFormModal, type ActivityFormPrefill, type LiveActivitySaveData } from './ActivityFormModal'
import './DailyAgendaView.css'

export interface DailyAgendaViewProps {
  mode: 'home' | 'schedule'
  onNavigate: (route: string) => void
  household: SharedHouseholdContext
  availableHouseholds?: SharedHouseholdContext[]
  onSelectHousehold?: (householdId: string) => void
  currentUser: SharedUserContext
  onSignOut?: () => void
  initialPrefill?: ActivityFormPrefill | null
}

type ScheduleFilterMode = 'selected_day' | 'upcoming' | 'no_date_yet'

function readInitialDateYmd(timeZone: string): string {
  if (typeof window !== 'undefined') {
    const params = new URLSearchParams(window.location.search)
    const dateParam = params.get('date')
    if (dateParam && isValidYmd(dateParam)) {
      return dateParam
    }
  }
  return getTodayYmdInTimeZone(timeZone)
}

function readInitialFilterMode(mode: 'home' | 'schedule'): ScheduleFilterMode {
  if (mode === 'schedule' && typeof window !== 'undefined') {
    const view = new URLSearchParams(window.location.search).get('view')
    if (view === 'upcoming') return 'upcoming'
    if (view === 'no_date_yet') return 'no_date_yet'
  }
  return 'selected_day'
}

function getActivityDayYmd(act: SavedActivity, timeZone: string): string | null {
  if (act.scheduled_start) {
    return formatYmdInTimeZone(act.scheduled_start, timeZone)
  }
  if (act.scheduled_date) {
    return act.scheduled_date.slice(0, 10)
  }
  return null
}

function isBusyOnlyRecord(act: SavedActivity): boolean {
  const anyAct = act as SavedActivity & { detail_level?: string; is_busy_only?: boolean }
  return anyAct.detail_level === 'busy_only' || Boolean(anyAct.is_busy_only)
}

export function DailyAgendaView({
  mode,
  onNavigate,
  household,
  availableHouseholds = [],
  onSelectHousehold,
  currentUser,
  onSignOut,
  initialPrefill = null,
}: DailyAgendaViewProps) {
  const [selectedDateYmd, setSelectedDateYmd] = useState<string>(() =>
    readInitialDateYmd(household.timezone)
  )
  const [filterMode, setFilterMode] = useState<ScheduleFilterMode>(() =>
    readInitialFilterMode(mode)
  )
  const [searchInput, setSearchInput] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')

  const [activities, setActivities] = useState<SavedActivity[]>([])
  const [childrenProfiles, setChildrenProfiles] = useState<ChildProfileSummary[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  const [showUnscheduled, setShowUnscheduled] = useState(false)
  const [showCompleted, setShowCompleted] = useState(false)
  const [openRowMenuId, setOpenRowMenuId] = useState<string | null>(null)
  const [showMoreMenu, setShowMoreMenu] = useState(false)
  const [batchMode, setBatchMode] = useState(false)
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({})
  const [snapshotNowMs, setSnapshotNowMs] = useState(() => Date.now())

  // Add / Edit modal
  const [isFormOpen, setIsFormOpen] = useState(() => Boolean(initialPrefill))
  const [editingActivity, setEditingActivity] = useState<SavedActivity | null>(null)
  const [isSaving, setIsSaving] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [staleVersionConflict, setStaleVersionConflict] = useState(false)

  const listAbortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(searchInput.trim()), 240)
    return () => clearTimeout(t)
  }, [searchInput])

  useEffect(() => {
    const onPopState = () => {
      setSelectedDateYmd(readInitialDateYmd(household.timezone))
      setFilterMode(readInitialFilterMode(mode))
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [household.timezone, mode])

  const todayYmd = getTodayYmdInTimeZone(household.timezone)

  const fetchAgendaData = useCallback(
    async (signal: AbortSignal) => {
      const baseParams =
        mode === 'schedule' && filterMode === 'upcoming'
          ? { from_date: todayYmd, limit: 100, q: debouncedQuery || undefined }
          : mode === 'schedule' && filterMode === 'no_date_yet'
            ? { unscheduled_only: true, limit: 100, q: debouncedQuery || undefined }
            : { limit: 100, q: debouncedQuery || undefined }

      const [firstPage, kidsRes] = await Promise.all([
        fetchActivitiesList(household.id, baseParams, signal),
        getChildProfiles(household.id).catch(() => ({ children: [] })),
      ])
      if (signal.aborted) return null

      let allActivities = firstPage.activities
      if (
        mode === 'schedule' &&
        filterMode === 'upcoming' &&
        firstPage.total_count > allActivities.length
      ) {
        let offset = allActivities.length
        while (offset < firstPage.total_count && offset < 500) {
          const nextPage = await fetchActivitiesList(
            household.id,
            { ...baseParams, offset },
            signal
          )
          if (signal.aborted) return null
          if (nextPage.activities.length === 0) break
          allActivities = allActivities.concat(nextPage.activities)
          offset += nextPage.activities.length
        }
      }
      return { allActivities, children: kidsRes.children }
    },
    [debouncedQuery, filterMode, household.id, mode, todayYmd]
  )

  const loadActivities = useCallback(
    async (showSpinner = true) => {
      if (!household.id) return
      listAbortRef.current?.abort()
      const ctrl = new AbortController()
      listAbortRef.current = ctrl
      if (showSpinner) {
        setLoading(true)
        setError(null)
      }
      try {
        const res = await fetchAgendaData(ctrl.signal)
        if (!res || ctrl.signal.aborted) return
        setActivities(res.allActivities)
        setChildrenProfiles(res.children)
        setSnapshotNowMs(Date.now())
        setSelectedIds({})
        setBatchMode(false)
        setOpenRowMenuId(null)
      } catch (err) {
        if (ctrl.signal.aborted) return
        setError(err instanceof Error ? err.message : 'Unable to load activities.')
      } finally {
        if (!ctrl.signal.aborted) setLoading(false)
      }
    },
    [fetchAgendaData, household.id]
  )

  useEffect(() => {
    if (!household.id) return
    listAbortRef.current?.abort()
    const ctrl = new AbortController()
    listAbortRef.current = ctrl
    void fetchAgendaData(ctrl.signal)
      .then((res) => {
        if (!res || ctrl.signal.aborted) return
        setActivities(res.allActivities)
        setChildrenProfiles(res.children)
        setSnapshotNowMs(Date.now())
        setSelectedIds({})
        setBatchMode(false)
        setOpenRowMenuId(null)
        setError(null)
      })
      .catch((err) => {
        if (ctrl.signal.aborted) return
        setError(err instanceof Error ? err.message : 'Unable to load activities.')
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false)
      })
    return () => ctrl.abort()
  }, [fetchAgendaData, household.id])

  useEffect(() => {
    if (!openRowMenuId && !showMoreMenu) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenRowMenuId(null)
        setShowMoreMenu(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [openRowMenuId, showMoreMenu])

  const handleDateChange = (nextYmd: string) => {
    if (!isValidYmd(nextYmd)) return
    setSelectedDateYmd(nextYmd)
    setFilterMode('selected_day')
    if (mode === 'schedule' && typeof window !== 'undefined') {
      const url = new URL(window.location.href)
      url.searchParams.delete('view')
      url.searchParams.set('date', nextYmd)
      window.history.pushState({}, '', url.pathname + url.search)
    }
  }

  const handleFilterModeChange = (nextMode: ScheduleFilterMode) => {
    setLoading(true)
    setError(null)
    setFilterMode(nextMode)
    if (mode === 'schedule' && typeof window !== 'undefined') {
      const url = new URL(window.location.href)
      if (nextMode === 'selected_day') {
        url.searchParams.delete('view')
      } else {
        url.searchParams.set('view', nextMode)
      }
      window.history.pushState({}, '', url.pathname + url.search)
    }
  }

  const tomorrowYmd = shiftYmd(todayYmd, 1)

  const { timedActive, dateOnlyActive, unscheduledActive, completedItems, upcomingGroups } = useMemo(() => {
    const timed: SavedActivity[] = []
    const dateOnly: SavedActivity[] = []
    const unscheduled: SavedActivity[] = []
    const completed: SavedActivity[] = []
    const upcomingByDate = new Map<string, { timed: SavedActivity[]; dateOnly: SavedActivity[] }>()
    const nowMs = snapshotNowMs

    for (const act of activities) {
      if (act.status === 'cancelled') continue
      const dayYmd = getActivityDayYmd(act, household.timezone)

      if (mode === 'schedule' && filterMode === 'no_date_yet') {
        if (dayYmd !== null) continue
        if (act.status === 'completed') {
          completed.push(act)
        } else {
          unscheduled.push(act)
        }
        continue
      }

      if (mode === 'schedule' && filterMode === 'upcoming') {
        if (dayYmd === null || dayYmd < todayYmd) continue
        if (act.status === 'completed') continue
        if (act.scheduled_start && act.status !== 'in_progress') {
          const endMs = act.scheduled_end ? Date.parse(act.scheduled_end) : null
          const startMs = Date.parse(act.scheduled_start)
          if (endMs !== null && !Number.isNaN(endMs)) {
            if (endMs <= nowMs) continue
          } else if (!Number.isNaN(startMs) && dayYmd === todayYmd && startMs < nowMs) {
            continue
          }
        }
        const bucket = upcomingByDate.get(dayYmd) ?? { timed: [], dateOnly: [] }
        if (act.scheduled_start) {
          bucket.timed.push(act)
        } else {
          bucket.dateOnly.push(act)
        }
        upcomingByDate.set(dayYmd, bucket)
        continue
      }

      // selected_day (always used on Home)
      if (dayYmd === null) {
        if (act.status === 'completed') {
          completed.push(act)
        } else {
          unscheduled.push(act)
        }
        continue
      }
      if (dayYmd !== selectedDateYmd) continue

      if (act.status === 'completed') {
        completed.push(act)
      } else if (act.scheduled_start) {
        timed.push(act)
      } else {
        dateOnly.push(act)
      }
    }

    timed.sort((a, b) => {
      const ta = a.scheduled_start ? Date.parse(a.scheduled_start) : 0
      const tb = b.scheduled_start ? Date.parse(b.scheduled_start) : 0
      return ta - tb
    })

    const groups = Array.from(upcomingByDate.entries())
      .sort(([da], [db]) => da.localeCompare(db))
      .map(([dateYmd, bucket]) => {
        bucket.timed.sort((a, b) => {
          const ta = a.scheduled_start ? Date.parse(a.scheduled_start) : 0
          const tb = b.scheduled_start ? Date.parse(b.scheduled_start) : 0
          return ta - tb
        })
        const label =
          dateYmd === todayYmd
            ? 'Today'
            : dateYmd === tomorrowYmd
              ? 'Tomorrow'
              : formatYmdDisplay(dateYmd)
        return {
          dateYmd,
          label,
          timed: bucket.timed,
          dateOnly: bucket.dateOnly,
        }
      })

    return {
      timedActive: timed,
      dateOnlyActive: dateOnly,
      unscheduledActive: unscheduled,
      completedItems: completed,
      upcomingGroups: groups,
    }
  }, [
    activities,
    filterMode,
    household.timezone,
    mode,
    selectedDateYmd,
    snapshotNowMs,
    todayYmd,
    tomorrowYmd,
  ])

  const openCreateModal = () => {
    setEditingActivity(null)
    setFormError(null)
    setStaleVersionConflict(false)
    setIsFormOpen(true)
  }

  const openEditModal = async (act: SavedActivity) => {
    setOpenRowMenuId(null)
    setFormError(null)
    setStaleVersionConflict(false)
    try {
      const latest = await fetchActivityDetail(household.id, act.id)
      setEditingActivity(latest)
      setIsFormOpen(true)
    } catch {
      setEditingActivity(act)
      setIsFormOpen(true)
    }
  }

  const handleSaveLive = async (data: LiveActivitySaveData) => {
    setIsSaving(true)
    setFormError(null)
    setStaleVersionConflict(false)
    try {
      if (data.isEdit && editingActivity && data.updatePayload) {
        await updateLiveActivity(household.id, editingActivity.id, data.updatePayload)
      } else if (data.createPayload) {
        await createLiveActivity(household.id, data.createPayload)
      }
      setIsFormOpen(false)
      setEditingActivity(null)
      await loadActivities()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setStaleVersionConflict(true)
        setFormError('This activity was updated elsewhere. Reload latest before saving.')
      } else {
        setFormError(err instanceof Error ? err.message : 'Unable to save activity.')
      }
    } finally {
      setIsSaving(false)
    }
  }

  const handleReloadLatest = async (): Promise<SavedActivity | null> => {
    if (!editingActivity) return null
    const latest = await fetchActivityDetail(household.id, editingActivity.id)
    setEditingActivity(latest)
    setStaleVersionConflict(false)
    setFormError(null)
    return latest
  }

  const handleComplete = async (act: SavedActivity) => {
    setOpenRowMenuId(null)
    setActionError(null)
    try {
      await manualCompleteActivity(household.id, act.id, act.version)
      await loadActivities()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to complete activity.')
    }
  }

  const handleReopen = async (act: SavedActivity) => {
    setOpenRowMenuId(null)
    setActionError(null)
    try {
      await manualReopenActivity(household.id, act.id, act.version)
      await loadActivities()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to reopen activity.')
    }
  }

  const handleCancel = async (act: SavedActivity) => {
    setOpenRowMenuId(null)
    setActionError(null)
    try {
      await cancelLiveActivity(household.id, act.id, act.version)
      await loadActivities()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to cancel activity.')
    }
  }

  const handleDeleteSingle = async (act: SavedActivity) => {
    setOpenRowMenuId(null)
    setActionError(null)
    try {
      await permanentDeleteActivities(household.id, [
        { activity_id: act.id, expected_version: act.version },
      ])
      await loadActivities()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to delete activity.')
    }
  }

  const selectedCount = Object.values(selectedIds).filter(Boolean).length

  const handleBatchDelete = async () => {
    const items = activities
      .filter((a) => selectedIds[a.id])
      .map((a) => ({ activity_id: a.id, expected_version: a.version }))
    if (items.length === 0) return
    setActionError(null)
    try {
      await permanentDeleteActivities(household.id, items)
      setSelectedIds({})
      setBatchMode(false)
      await loadActivities()
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Unable to delete selected activities.')
    }
  }

  const renderRow = (act: SavedActivity, forcedTimeLabel?: string) => {
    const busyOnly = isBusyOnlyRecord(act)
    const timeLabel =
      forcedTimeLabel ??
      (act.scheduled_start
        ? formatTimeInTimeZone(act.scheduled_start, household.timezone)
        : act.scheduled_date
          ? 'Time not set'
          : 'No date yet')

    const dayLabel =
      mode === 'schedule' && filterMode === 'upcoming' && act.scheduled_date
        ? formatYmdDisplay(act.scheduled_date.slice(0, 10))
        : null

    if (busyOnly) {
      return (
        <li key={act.id} className="agenda-row is-busy">
          <div className="agenda-row-time">{timeLabel}</div>
          <div className="agenda-row-main">
            <span className="agenda-row-title">Busy</span>
            {dayLabel && <span className="agenda-row-meta">{dayLabel}</span>}
          </div>
        </li>
      )
    }

    const isDone = act.status === 'completed'

    return (
      <li key={act.id} className={`agenda-row ${isDone ? 'is-completed' : ''}`}>
        {batchMode && (
          <input
            type="checkbox"
            className="agenda-row-check"
            aria-label={`Select ${act.title}`}
            checked={Boolean(selectedIds[act.id])}
            onChange={(e) =>
              setSelectedIds((prev) => ({ ...prev, [act.id]: e.target.checked }))
            }
          />
        )}

        <div className="agenda-row-time">{timeLabel}</div>

          <div className="agenda-row-main">
          <span className="agenda-row-title">{act.title}</span>
          {(act.status === 'in_progress' || act.location) && (
            <span className="agenda-row-meta">
              {[act.status === 'in_progress' ? 'In progress' : null, act.location]
                .filter(Boolean)
                .join(' · ')}
            </span>
          )}
        </div>

        <div className="agenda-row-actions">
          <button
            type="button"
            className="agenda-menu-trigger"
            aria-label={`Actions for ${act.title}`}
            aria-expanded={openRowMenuId === act.id}
            onClick={() => setOpenRowMenuId((cur) => (cur === act.id ? null : act.id))}
          >
            •••
          </button>

          {openRowMenuId === act.id && (
            <div className="agenda-row-menu" role="menu">
              <button type="button" role="menuitem" onClick={() => void openEditModal(act)}>
                Edit
              </button>
              {isDone ? (
                <button type="button" role="menuitem" onClick={() => void handleReopen(act)}>
                  Reopen
                </button>
              ) : (
                <button type="button" role="menuitem" onClick={() => void handleComplete(act)}>
                  Mark complete
                </button>
              )}
              <button type="button" role="menuitem" onClick={() => void handleCancel(act)}>
                Cancel
              </button>
              <button
                type="button"
                role="menuitem"
                className="is-danger"
                onClick={() => void handleDeleteSingle(act)}
              >
                Delete
              </button>
            </div>
          )}
        </div>
      </li>
    )
  }

  const activeDayItems = [...timedActive, ...dateOnlyActive]
  const isEmpty = activeDayItems.length === 0 && unscheduledActive.length === 0 && completedItems.length === 0

  return (
    <HouseholdShell
      activeNav={mode === 'home' ? 'overview' : 'planner'}
      onNavigate={onNavigate}
      household={household}
      availableHouseholds={availableHouseholds}
      onSelectHousehold={onSelectHousehold}
      currentUser={currentUser}
      onSignOut={onSignOut}
    >
      <div className="agenda-page">
        <header className="agenda-header">
          <div className="agenda-title-group">
            <h1 className="agenda-title">Your day, together.</h1>
            <p className="agenda-subtitle">
              {selectedDateYmd === todayYmd ? 'Today' : formatYmdDisplay(selectedDateYmd)} ·{' '}
              {household.name}
            </p>
          </div>

          <div className="agenda-primary-actions">
            <button type="button" className="agenda-btn-primary" onClick={openCreateModal}>
              + Add activity
            </button>
            <button
              type="button"
              className="agenda-btn-secondary"
              onClick={() => onNavigate('/assistant')}
            >
              Ask assistant
            </button>
          </div>
        </header>

        <div className="agenda-controls">
          <div className="agenda-date-nav">
            <button
              type="button"
              className="agenda-nav-btn"
              onClick={() => handleDateChange(todayYmd)}
            >
              Today
            </button>
            <button
              type="button"
              className="agenda-nav-icon"
              aria-label="Previous day"
              onClick={() => handleDateChange(shiftYmd(selectedDateYmd, -1))}
            >
              ‹
            </button>
            <input
              type="date"
              className="agenda-date-input"
              aria-label="Choose date"
              value={selectedDateYmd}
              onChange={(e) => handleDateChange(e.target.value)}
            />
            <button
              type="button"
              className="agenda-nav-icon"
              aria-label="Next day"
              onClick={() => handleDateChange(shiftYmd(selectedDateYmd, 1))}
            >
              ›
            </button>
          </div>

          {mode === 'schedule' && (
            <div className="agenda-schedule-tools">
              <div className="agenda-filter-pills" role="tablist" aria-label="Schedule view">
                <button
                  type="button"
                  role="tab"
                  aria-selected={filterMode === 'selected_day'}
                  className={`agenda-pill ${filterMode === 'selected_day' ? 'is-active' : ''}`}
                  onClick={() => handleFilterModeChange('selected_day')}
                >
                  Day
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={filterMode === 'upcoming'}
                  className={`agenda-pill ${filterMode === 'upcoming' ? 'is-active' : ''}`}
                  onClick={() => handleFilterModeChange('upcoming')}
                >
                  Upcoming
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={filterMode === 'no_date_yet'}
                  className={`agenda-pill ${filterMode === 'no_date_yet' ? 'is-active' : ''}`}
                  onClick={() => handleFilterModeChange('no_date_yet')}
                >
                  No date yet
                </button>
              </div>

              <input
                type="search"
                className="agenda-search"
                placeholder="Filter…"
                aria-label="Filter activities"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
              />

              <div className="agenda-more-wrap">
                <button
                  type="button"
                  className="agenda-nav-btn"
                  aria-expanded={showMoreMenu}
                  onClick={() => setShowMoreMenu((v) => !v)}
                >
                  More
                </button>
                {showMoreMenu && (
                  <div className="agenda-row-menu" role="menu">
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setShowMoreMenu(false)
                        setBatchMode((v) => {
                          if (v) setSelectedIds({})
                          return !v
                        })
                      }}
                    >
                      {batchMode ? 'Done selecting' : 'Select activities'}
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {batchMode && selectedCount > 0 && (
          <div className="agenda-batch-bar">
            <span>{selectedCount} selected</span>
            <button type="button" className="agenda-batch-delete" onClick={handleBatchDelete}>
              Delete selected
            </button>
          </div>
        )}

        {(error || actionError) && (
          <div className="agenda-error" role="alert">
            <span>{actionError || error}</span>
            <button
              type="button"
              onClick={() => {
                setActionError(null)
                void loadActivities()
              }}
            >
              Retry
            </button>
          </div>
        )}

        {loading ? (
          <div className="agenda-empty">
            {filterMode === 'upcoming' ? 'Loading upcoming plans…' : 'Loading your day…'}
          </div>
        ) : mode === 'schedule' && filterMode === 'upcoming' ? (
          upcomingGroups.length === 0 ? (
            <div className="agenda-empty">
              <p>No upcoming scheduled activities yet.</p>
            </div>
          ) : (
            <div className="agenda-sections">
              {upcomingGroups.map((group) => (
                <section key={group.dateYmd} className="agenda-upcoming-group">
                  <h2 className="agenda-group-heading">{group.label}</h2>
                  <ul className="agenda-list">
                    {group.timed.map((act) => renderRow(act))}
                    {group.dateOnly.map((act) => renderRow(act, 'Time not set'))}
                  </ul>
                </section>
              ))}
            </div>
          )
        ) : isEmpty ? (
          <div className="agenda-empty">
            <p>Nothing planned for this day yet.</p>
          </div>
        ) : (
          <div className="agenda-sections">
            {activeDayItems.length > 0 && (
              <ul className="agenda-list">
                {timedActive.map((act) => renderRow(act))}
                {dateOnlyActive.map((act) => renderRow(act, 'Time not set'))}
              </ul>
            )}

            {mode === 'schedule' && filterMode === 'no_date_yet' && unscheduledActive.length > 0 && (
              <ul className="agenda-list">
                {unscheduledActive.map((act) => renderRow(act, 'No date yet'))}
              </ul>
            )}

            {!(mode === 'schedule' && filterMode === 'no_date_yet') &&
              unscheduledActive.length > 0 && (
                <section className="agenda-collapsible">
                  <button
                    type="button"
                    className="agenda-collapse-toggle"
                    aria-expanded={showUnscheduled}
                    onClick={() => setShowUnscheduled((v) => !v)}
                  >
                    <span>No date yet ({unscheduledActive.length})</span>
                    <span>{showUnscheduled ? '▴' : '▾'}</span>
                  </button>
                  {showUnscheduled && (
                    <ul className="agenda-list">
                      {unscheduledActive.map((act) => renderRow(act, 'No date yet'))}
                    </ul>
                  )}
                </section>
              )}

            {completedItems.length > 0 && (
              <section className="agenda-collapsible">
                <button
                  type="button"
                  className="agenda-collapse-toggle"
                  aria-expanded={showCompleted}
                  onClick={() => setShowCompleted((v) => !v)}
                >
                  <span>Completed ({completedItems.length})</span>
                  <span>{showCompleted ? '▴' : '▾'}</span>
                </button>
                {showCompleted && (
                  <ul className="agenda-list">{completedItems.map((act) => renderRow(act))}</ul>
                )}
              </section>
            )}
          </div>
        )}

        {isFormOpen && (
          <ActivityFormModal
            isOpen={isFormOpen}
            onClose={() => {
              setIsFormOpen(false)
              setEditingActivity(null)
              setFormError(null)
              setStaleVersionConflict(false)
            }}
            onSaveLive={handleSaveLive}
            initialLiveActivity={editingActivity}
            prefill={
              !editingActivity
                ? initialPrefill ?? { date: selectedDateYmd }
                : undefined
            }
            householdTimezone={household.timezone}
            childrenProfiles={childrenProfiles}
            isSaving={isSaving}
            error={formError}
            staleVersionConflict={staleVersionConflict}
            onReloadLatest={handleReloadLatest}
          />
        )}
      </div>
    </HouseholdShell>
  )
}
