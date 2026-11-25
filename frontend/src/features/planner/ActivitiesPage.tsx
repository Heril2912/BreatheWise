import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import {
  cancelActivity,
  createActivity,
  fetchActivitiesList,
  fetchActivityDetail,
  permanentDeleteActivities,
  updateActivity,
  type ActivityStatus,
  type ManualUpdateActivityPayload,
  type SavedActivity,
} from '../../api/assistant'
import './ActivitiesPage.css'

interface ActivitiesPageProps {
  householdId: string
  householdName: string
  householdTimezone: string
  onOpenConversation: () => void
}

type DatePreset = 'all' | 'today' | 'tomorrow' | 'upcoming' | 'unscheduled'

function formatLocalIsoDate(offsetDays: number, timeZone: string): string {
  const d = new Date(Date.now() + offsetDays * 86_400_000)
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(d)
    const y = parts.find((p) => p.type === 'year')?.value ?? '2026'
    const m = parts.find((p) => p.type === 'month')?.value ?? '01'
    const day = parts.find((p) => p.type === 'day')?.value ?? '01'
    return `${y}-${m}-${day}`
  } catch {
    return d.toISOString().slice(0, 10)
  }
}

function formatScheduleLabel(a: SavedActivity, timeZone: string): string {
  if (a.scheduled_start) {
    try {
      return new Intl.DateTimeFormat(undefined, {
        timeZone,
        dateStyle: 'medium',
        timeStyle: 'short',
      }).format(new Date(a.scheduled_start))
    } catch {
      return a.scheduled_start
    }
  }
  if (a.scheduled_date) {
    return `${a.scheduled_date} (Time not set)`
  }
  return 'Not scheduled'
}

const PAGE_LIMIT = 20

export function ActivitiesPage({
  householdId,
  householdName,
  householdTimezone,
  onOpenConversation,
}: ActivitiesPageProps) {
  const [searchInput, setSearchInput] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<'active' | ActivityStatus>('active')
  const [datePreset, setDatePreset] = useState<DatePreset>('all')
  const [offset, setOffset] = useState(0)

  const [activities, setActivities] = useState<SavedActivity[]>([])
  const [totalCount, setTotalCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [selectedActivity, setSelectedActivity] = useState<SavedActivity | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // Create / Edit form state
  const [formMode, setFormMode] = useState<'create' | 'edit' | null>(null)
  const [formTitle, setFormTitle] = useState('')
  const [formDate, setFormDate] = useState('')
  const [formTime, setFormTime] = useState('')
  const [formLocation, setFormLocation] = useState('')
  const [formDescription, setFormDescription] = useState('')
  const [formVersion, setFormVersion] = useState<number>(1)
  const [formError, setFormError] = useState<string | null>(null)
  const [formSubmitting, setFormSubmitting] = useState(false)
  const [createIdempotencyKey, setCreateIdempotencyKey] = useState<string>('')

  // Cancel confirmation state
  const [confirmCancel, setConfirmCancel] = useState(false)
  const [cancelling, setCancelling] = useState(false)

  // Checkbox selection & permanent delete state
  const [selectedIds, setSelectedIds] = useState<Record<string, number>>({})
  const [confirmPermanentDelete, setConfirmPermanentDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const selectAllRef = useRef<HTMLInputElement | null>(null)
  const deleteCancelBtnRef = useRef<HTMLButtonElement | null>(null)

  const listAbortRef = useRef<AbortController | null>(null)
  const detailAbortRef = useRef<AbortController | null>(null)
  const lastTriggerRef = useRef<HTMLButtonElement | null>(null)
  const closeBtnRef = useRef<HTMLButtonElement | null>(null)

  // Debounce search input
  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedQuery(searchInput.trim())
      setOffset(0)
    }, 250)
    return () => clearTimeout(t)
  }, [searchInput])

  // Clear selection when household, filters, or page changes
  useEffect(() => {
    setSelectedIds({})
  }, [householdId, debouncedQuery, statusFilter, datePreset, offset])

  // Sync indeterminate state on header checkbox
  const selectedOnPage = activities.filter((a) => selectedIds[a.id] !== undefined)
  const allOnPageSelected = activities.length > 0 && selectedOnPage.length === activities.length
  const someOnPageSelected = selectedOnPage.length > 0 && selectedOnPage.length < activities.length

  useEffect(() => {
    if (selectAllRef.current) {
      selectAllRef.current.indeterminate = someOnPageSelected
    }
  }, [someOnPageSelected])

  useEffect(() => {
    if (confirmPermanentDelete) {
      deleteCancelBtnRef.current?.focus()
    }
  }, [confirmPermanentDelete])

  const toggleSelectAllOnPage = () => {
    if (allOnPageSelected) {
      setSelectedIds({})
    } else {
      const next: Record<string, number> = {}
      for (const a of activities) {
        next[a.id] = a.version
      }
      setSelectedIds(next)
    }
  }

  const toggleSelectRow = (a: SavedActivity) => {
    setSelectedIds((prev) => {
      const next = { ...prev }
      if (next[a.id] !== undefined) {
        delete next[a.id]
      } else {
        next[a.id] = a.version
      }
      return next
    })
  }

  const handleConfirmPermanentDelete = async () => {
    if (selectedOnPage.length === 0) return
    setDeleting(true)
    setDeleteError(null)
    try {
      const items = selectedOnPage.map((a) => ({
        activity_id: a.id,
        expected_version: selectedIds[a.id] ?? a.version,
      }))
      const res = await permanentDeleteActivities(householdId, items)
      const deletedSet = new Set(res.deleted_ids)
      if (selectedActivity && deletedSet.has(selectedActivity.id)) {
        closeDetail()
      }
      setSelectedIds({})
      setConfirmPermanentDelete(false)
      setNotice(
        `Permanently deleted ${res.deleted_count} ${res.deleted_count === 1 ? 'activity' : 'activities'}.`
      )
      if (activities.length === res.deleted_count && offset > 0) {
        setOffset(Math.max(0, offset - PAGE_LIMIT))
      } else {
        await loadActivities()
      }
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : 'Could not permanently delete selected activities.'
      )
    } finally {
      setDeleting(false)
    }
  }

  // Reset scoped state on household switch
  useEffect(() => {
    setActivities([])
    setTotalCount(0)
    setSelectedActivity(null)
    setOffset(0)
    setError(null)
  }, [householdId])

  const loadActivities = useCallback(async () => {
    listAbortRef.current?.abort()
    const ctrl = new AbortController()
    listAbortRef.current = ctrl

    setLoading(true)
    setError(null)

    const today = formatLocalIsoDate(0, householdTimezone)
    const tomorrow = formatLocalIsoDate(1, householdTimezone)

    let from_date: string | undefined
    let to_date: string | undefined
    let unscheduled_only = false

    if (datePreset === 'today') {
      from_date = today
      to_date = today
    } else if (datePreset === 'tomorrow') {
      from_date = tomorrow
      to_date = tomorrow
    } else if (datePreset === 'upcoming') {
      from_date = today
    } else if (datePreset === 'unscheduled') {
      unscheduled_only = true
    }

    try {
      const res = await fetchActivitiesList(
        householdId,
        {
          q: debouncedQuery || undefined,
          status: statusFilter === 'active' ? undefined : statusFilter,
          include_archived: statusFilter === 'completed',
          unscheduled_only,
          from_date,
          to_date,
          limit: PAGE_LIMIT,
          offset,
        },
        ctrl.signal
      )
      if (ctrl.signal.aborted) return
      setActivities(res.activities)
      setTotalCount(res.total_count)
    } catch (err) {
      if (ctrl.signal.aborted) return
      setError(err instanceof Error ? err.message : 'Unable to load activities.')
    } finally {
      if (!ctrl.signal.aborted) {
        setLoading(false)
      }
    }
  }, [householdId, householdTimezone, debouncedQuery, statusFilter, datePreset, offset])

  useEffect(() => {
    void loadActivities()
    return () => listAbortRef.current?.abort()
  }, [loadActivities])

  const openDetail = async (activityId: string, triggerEl: HTMLButtonElement) => {
    lastTriggerRef.current = triggerEl
    detailAbortRef.current?.abort()
    const ctrl = new AbortController()
    detailAbortRef.current = ctrl

    setDetailLoading(true)
    setDetailError(null)
    try {
      const detail = await fetchActivityDetail(householdId, activityId, ctrl.signal)
      if (ctrl.signal.aborted) return
      setSelectedActivity(detail)
      requestAnimationFrame(() => closeBtnRef.current?.focus())
    } catch (err) {
      if (ctrl.signal.aborted) return
      setDetailError(err instanceof Error ? err.message : 'Unable to load activity details.')
    } finally {
      if (!ctrl.signal.aborted) {
        setDetailLoading(false)
      }
    }
  }

  const closeDetail = useCallback(() => {
    detailAbortRef.current?.abort()
    setSelectedActivity(null)
    setDetailError(null)
    setConfirmCancel(false)
    lastTriggerRef.current?.focus()
  }, [])

  const openCreateForm = () => {
    setFormMode('create')
    setFormTitle('')
    setFormDate('')
    setFormTime('')
    setFormLocation('')
    setFormDescription('')
    setFormError(null)
    setCreateIdempotencyKey(
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `act-${Date.now()}`
    )
  }

  const openEditForm = (act: SavedActivity) => {
    setFormMode('edit')
    setFormTitle(act.title)
    setFormVersion(act.version)
    if (act.scheduled_start) {
      const d = new Date(act.scheduled_start)
      setFormDate(formatLocalIsoDate(0, householdTimezone).slice(0, 10))
      try {
        const parts = new Intl.DateTimeFormat('en-CA', {
          timeZone: householdTimezone,
          year: 'numeric',
          month: '2-digit',
          day: '2-digit',
          hour: '2-digit',
          minute: '2-digit',
          hour12: false,
        }).formatToParts(d)
        const get = (t: string) => parts.find((p) => p.type === t)?.value ?? ''
        setFormDate(`${get('year')}-${get('month')}-${get('day')}`)
        setFormTime(`${get('hour')}:${get('minute')}`)
      } catch {
        setFormDate(act.scheduled_start.slice(0, 10))
        setFormTime(act.scheduled_start.slice(11, 16))
      }
    } else {
      setFormDate(act.scheduled_date ?? '')
      setFormTime('')
    }
    setFormLocation(act.location ?? '')
    setFormDescription(act.description ?? '')
    setFormError(null)
  }

  const handleFormSubmit = async (e: FormEvent) => {
    e.preventDefault()
    const trimmedTitle = formTitle.trim()
    if (!trimmedTitle) {
      setFormError('Title is required.')
      return
    }
    if (formTime && !formDate) {
      setFormError('Please select a date when specifying a start time.')
      return
    }

    setFormSubmitting(true)
    setFormError(null)

    const scheduled_start =
      formDate && formTime ? `${formDate}T${formTime}:00` : null
    const scheduled_date = formDate && !formTime ? formDate : null

    try {
      if (formMode === 'create') {
        await createActivity(
          householdId,
          {
            title: trimmedTitle,
            location: formLocation.trim() || null,
            description: formDescription.trim() || null,
            scheduled_date,
            scheduled_start,
          },
          createIdempotencyKey
        )
        setNotice('Activity added.')
        setFormMode(null)
        await loadActivities()
      } else if (formMode === 'edit' && selectedActivity) {
        const clear_fields: string[] = []
        if (!formLocation.trim() && selectedActivity.location) {
          clear_fields.push('location')
        }
        if (!formDescription.trim() && selectedActivity.description) {
          clear_fields.push('description')
        }
        if (!formDate && (selectedActivity.scheduled_date || selectedActivity.scheduled_start)) {
          clear_fields.push('scheduled_date', 'scheduled_start')
        } else if (formDate && !formTime && selectedActivity.scheduled_start) {
          clear_fields.push('scheduled_start')
        }

        const payload: ManualUpdateActivityPayload = {
          expected_version: formVersion,
          title: trimmedTitle,
          location: formLocation.trim() || undefined,
          description: formDescription.trim() || undefined,
          scheduled_date: scheduled_date ?? undefined,
          scheduled_start: scheduled_start ?? undefined,
          clear_fields: clear_fields.length > 0 ? clear_fields : undefined,
        }
        const updated = await updateActivity(
          householdId,
          selectedActivity.id,
          payload
        )
        setSelectedActivity(updated)
        setNotice('Activity updated.')
        setFormMode(null)
        await loadActivities()
      }
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'Unable to save activity.')
    } finally {
      setFormSubmitting(false)
    }
  }

  const handleConfirmCancel = async () => {
    if (!selectedActivity) return
    setCancelling(true)
    setDetailError(null)
    try {
      const updated = await cancelActivity(
        householdId,
        selectedActivity.id,
        selectedActivity.version
      )
      setSelectedActivity(updated)
      setConfirmCancel(false)
      setNotice('Activity cancelled.')
      await loadActivities()
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : 'Unable to cancel activity.')
    } finally {
      setCancelling(false)
    }
  }

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && (selectedActivity || detailError)) {
        closeDetail()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selectedActivity, detailError, closeDetail])

  return (
    <div className="activities-page">
      <header className="activities-header">
        <div>
          <h1 className="activities-title">Activities</h1>
          <p className="activities-subtitle">
            Saved plans for {householdName} ({householdTimezone})
          </p>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="activities-row-btn"
            style={{
              backgroundColor: 'var(--act-primary)',
              color: 'var(--act-primary-text)',
              borderColor: 'var(--act-primary)',
            }}
            onClick={openCreateForm}
          >
            Add activity
          </button>
          <button
            type="button"
            className="activities-row-btn"
            onClick={onOpenConversation}
          >
            Open conversation
          </button>
        </div>
      </header>

      {notice && (
        <div
          role="status"
          style={{
            padding: '0.65rem 1rem',
            borderRadius: '8px',
            backgroundColor: 'var(--act-surface-muted)',
            border: '1px solid var(--act-border-strong)',
            fontSize: '0.9rem',
          }}
        >
          {notice}
        </div>
      )}

      <div className="activities-filters" role="search" aria-label="Filter activities">
        <input
          type="search"
          className="activities-search"
          aria-label="Search activities by title"
          placeholder="Search by title…"
          maxLength={200}
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
        />

        <select
          className="activities-select"
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value as 'active' | ActivityStatus)
            setOffset(0)
          }}
        >
          <option value="active">Active (Planned &amp; In progress)</option>
          <option value="planned">Planned</option>
          <option value="in_progress">In progress</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
        </select>

        <select
          className="activities-select"
          aria-label="Filter by date"
          value={datePreset}
          onChange={(e) => {
            setDatePreset(e.target.value as DatePreset)
            setOffset(0)
          }}
        >
          <option value="all">All dates</option>
          <option value="today">Today</option>
          <option value="tomorrow">Tomorrow</option>
          <option value="upcoming">Upcoming</option>
          <option value="unscheduled">Unscheduled</option>
        </select>
      </div>

      {error && (
        <div className="activities-error" role="alert">
          {error}
        </div>
      )}

      {activities.length > 0 && (
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: '0.75rem',
            marginBottom: '0.75rem',
          }}
        >
          <span style={{ fontSize: '0.875rem', color: 'var(--text-muted, #52525b)' }}>
            {selectedOnPage.length} selected
          </span>
          <button
            type="button"
            className="activities-row-btn"
            disabled={selectedOnPage.length === 0 || deleting}
            onClick={() => {
              setDeleteError(null)
              setConfirmPermanentDelete(true)
            }}
            style={{
              color: selectedOnPage.length > 0 ? '#b91c1c' : undefined,
              borderColor: selectedOnPage.length > 0 ? '#fca5a5' : undefined,
            }}
          >
            Delete selected
          </button>
        </div>
      )}

      {loading && activities.length === 0 ? (
        <div className="activities-empty">Loading activities…</div>
      ) : activities.length === 0 ? (
        <div className="activities-empty">
          No activities match the current filters.
        </div>
      ) : (
        <div className="activities-table-wrap">
          <table className="activities-table">
            <thead>
              <tr>
                <th style={{ width: '2.5rem' }}>
                  <input
                    ref={selectAllRef}
                    type="checkbox"
                    aria-label="Select all activities on this page"
                    checked={allOnPageSelected}
                    onChange={toggleSelectAllOnPage}
                  />
                </th>
                <th>Title</th>
                <th>Schedule</th>
                <th>Status</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {activities.map((a) => {
                const scheduleLabel = formatScheduleLabel(a, householdTimezone)
                const isChecked = selectedIds[a.id] !== undefined
                return (
                  <tr key={a.id}>
                    <td onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        aria-label={`Select ${a.title}, ${scheduleLabel}`}
                        checked={isChecked}
                        onChange={() => toggleSelectRow(a)}
                      />
                    </td>
                    <td>{a.title}</td>
                    <td>{scheduleLabel}</td>
                    <td>{a.status.replace('_', ' ')}</td>
                    <td>
                      <button
                        type="button"
                        className="activities-row-btn"
                        onClick={(e) => void openDetail(a.id, e.currentTarget)}
                      >
                        Details
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="activities-pagination">
        <span>
          Showing {activities.length} of {totalCount}
        </span>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          <button
            type="button"
            className="activities-row-btn"
            disabled={offset === 0 || loading}
            onClick={() => setOffset(Math.max(0, offset - PAGE_LIMIT))}
          >
            Previous
          </button>
          <button
            type="button"
            className="activities-row-btn"
            disabled={offset + PAGE_LIMIT >= totalCount || loading}
            onClick={() => setOffset(offset + PAGE_LIMIT)}
          >
            Next
          </button>
        </div>
      </div>

      {confirmPermanentDelete && (
        <div
          className="activities-drawer-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget && !deleting) {
              setConfirmPermanentDelete(false)
            }
          }}
        >
          <div
            className="activities-drawer"
            role="dialog"
            aria-modal="true"
            aria-labelledby="permanent-delete-dialog-title"
          >
            <div className="activities-drawer-header">
              <strong id="permanent-delete-dialog-title">
                Permanently delete {selectedOnPage.length}{' '}
                {selectedOnPage.length === 1 ? 'activity' : 'activities'}?
              </strong>
              <button
                type="button"
                className="activities-row-btn"
                disabled={deleting}
                onClick={() => setConfirmPermanentDelete(false)}
              >
                Close
              </button>
            </div>
            <p style={{ marginTop: 0 }}>
              This permanently deletes the selected activities and cannot be undone.
            </p>
            <ul style={{ paddingLeft: '1.25rem', marginBottom: '1rem' }}>
              {selectedOnPage.map((a) => (
                <li key={a.id} style={{ marginBottom: '0.25rem' }}>
                  <strong>{a.title}</strong> — {formatScheduleLabel(a, householdTimezone)}
                </li>
              ))}
            </ul>
            {deleteError && (
              <div className="activities-error" role="alert" style={{ marginBottom: '0.75rem' }}>
                {deleteError}
              </div>
            )}
            <div style={{ display: 'flex', gap: '0.5rem', justifyContent: 'flex-end' }}>
              <button
                ref={deleteCancelBtnRef}
                type="button"
                className="activities-row-btn"
                disabled={deleting}
                onClick={() => setConfirmPermanentDelete(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="activities-row-btn"
                disabled={deleting}
                onClick={() => void handleConfirmPermanentDelete()}
                style={{
                  color: '#ffffff',
                  backgroundColor: '#b91c1c',
                  borderColor: '#b91c1c',
                }}
              >
                {deleting ? 'Deleting…' : 'Permanently delete'}
              </button>
            </div>
          </div>
        </div>
      )}

      {(selectedActivity || detailLoading || detailError) && (
        <div
          className="activities-drawer-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget) closeDetail()
          }}
        >
          <aside
            className="activities-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Activity details"
          >
            <div className="activities-drawer-header">
              <strong>{selectedActivity?.title ?? 'Activity details'}</strong>
              <button
                ref={closeBtnRef}
                type="button"
                className="activities-row-btn"
                onClick={closeDetail}
              >
                Close
              </button>
            </div>

            {detailLoading && <p>Loading details…</p>}
            {detailError && (
              <div className="activities-error" role="alert">
                {detailError}
              </div>
            )}

            {selectedActivity && (
              <dl className="activities-detail-list">
                <div>
                  <dt>Status</dt>
                  <dd>{selectedActivity.status.replace('_', ' ')}</dd>
                </div>
                <div>
                  <dt>Schedule</dt>
                  <dd>{formatScheduleLabel(selectedActivity, householdTimezone)}</dd>
                </div>
                {selectedActivity.location && (
                  <div>
                    <dt>Location</dt>
                    <dd>{selectedActivity.location}</dd>
                  </div>
                )}
                {selectedActivity.description && (
                  <div>
                    <dt>Notes</dt>
                    <dd>{selectedActivity.description}</dd>
                  </div>
                )}
              </dl>
            )}

            {selectedActivity && selectedActivity.status !== 'cancelled' && (
                <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem', flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    className="activities-row-btn"
                    onClick={() => openEditForm(selectedActivity)}
                  >
                    Edit
                  </button>
                  {!confirmCancel ? (
                    <button
                      type="button"
                      className="activities-row-btn"
                      onClick={() => setConfirmCancel(true)}
                    >
                      Cancel activity
                    </button>
                  ) : (
                    <div
                      style={{
                        width: '100%',
                        padding: '0.75rem',
                        borderRadius: '8px',
                        border: '1px solid var(--act-error-border)',
                        backgroundColor: 'var(--act-error-bg)',
                      }}
                    >
                      <p style={{ margin: '0 0 0.5rem', fontSize: '0.88rem' }}>
                        <strong>Cancel this activity?</strong> It will leave the active list and remain under Cancelled.
                      </p>
                      <div style={{ display: 'flex', gap: '0.5rem' }}>
                        <button
                          type="button"
                          className="activities-row-btn"
                          disabled={cancelling}
                          onClick={() => void handleConfirmCancel()}
                        >
                          {cancelling ? 'Cancelling…' : 'Confirm cancel'}
                        </button>
                        <button
                          type="button"
                          className="activities-row-btn"
                          onClick={() => setConfirmCancel(false)}
                        >
                          Keep activity
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}
          </aside>
        </div>
      )}

      {formMode && (
        <div
          className="activities-drawer-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget && !formSubmitting) setFormMode(null)
          }}
        >
          <aside
            className="activities-drawer"
            role="dialog"
            aria-modal="true"
            aria-label={formMode === 'create' ? 'Add activity' : 'Edit activity'}
          >
            <div className="activities-drawer-header">
              <strong>{formMode === 'create' ? 'Add activity' : 'Edit activity'}</strong>
              <button
                type="button"
                className="activities-row-btn"
                disabled={formSubmitting}
                onClick={() => setFormMode(null)}
              >
                Close
              </button>
            </div>

            {formError && (
              <div className="activities-error" role="alert">
                {formError}
              </div>
            )}

            <form
              onSubmit={(e) => void handleFormSubmit(e)}
              style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}
            >
              <label style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.9rem' }}>
                <span>Title *</span>
                <input
                  type="text"
                  className="activities-search"
                  required
                  maxLength={200}
                  value={formTitle}
                  onChange={(e) => setFormTitle(e.target.value)}
                />
              </label>

              <label style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.9rem' }}>
                <span>Date (optional)</span>
                <input
                  type="date"
                  className="activities-search"
                  value={formDate}
                  onChange={(e) => setFormDate(e.target.value)}
                />
              </label>

              <label style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.9rem' }}>
                <span>Start time ({householdTimezone}, optional)</span>
                <input
                  type="time"
                  className="activities-search"
                  value={formTime}
                  onChange={(e) => setFormTime(e.target.value)}
                />
              </label>

              <label style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.9rem' }}>
                <span>Location (optional)</span>
                <input
                  type="text"
                  className="activities-search"
                  maxLength={200}
                  value={formLocation}
                  onChange={(e) => setFormLocation(e.target.value)}
                />
              </label>

              <label style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.9rem' }}>
                <span>Notes (optional)</span>
                <textarea
                  className="activities-search"
                  rows={3}
                  maxLength={2000}
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                />
              </label>

              <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.25rem' }}>
                <button
                  type="submit"
                  className="activities-row-btn"
                  disabled={formSubmitting}
                  style={{
                    backgroundColor: 'var(--act-primary)',
                    color: 'var(--act-primary-text)',
                    borderColor: 'var(--act-primary)',
                  }}
                >
                  {formSubmitting ? 'Saving…' : 'Save'}
                </button>
                <button
                  type="button"
                  className="activities-row-btn"
                  disabled={formSubmitting}
                  onClick={() => setFormMode(null)}
                >
                  Cancel
                </button>
              </div>
            </form>
          </aside>
        </div>
      )}
    </div>
  )
}
