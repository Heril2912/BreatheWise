import { useState, useMemo, useEffect, useRef } from 'react'
import {
  type SavedActivity,
  type ManualCreateActivityPayload,
  type ManualUpdateActivityPayload,
  type SubjectType,
} from '../../api/assistant'
import { type ChildProfileSummary } from '../../api/households'
import {
  formatYmdInTimeZone,
  getHhMmInTimeZone,
  getTodayYmdInTimeZone,
  zonedDateTimeToUtcIso,
} from '../../shared/dateTime'
import { Button } from '../../components/Button'

export interface ActivityFormPrefill {
  title?: string
  description?: string
  date?: string
  time?: string
  endTime?: string
  location?: string
  subjectType?: SubjectType
  subjectChildId?: string | null
}

export interface LiveActivitySaveData {
  isEdit: boolean
  createPayload?: ManualCreateActivityPayload
  updatePayload?: ManualUpdateActivityPayload
}

interface ActivityFormModalProps {
  isOpen: boolean
  onClose: () => void
  onSaveLive?: (data: LiveActivitySaveData) => Promise<void>
  initialLiveActivity?: SavedActivity | null
  prefill?: ActivityFormPrefill | null
  householdTimezone: string
  childrenProfiles?: ChildProfileSummary[]
  isSaving: boolean
  error: string | null
  staleVersionConflict: boolean
  onReloadLatest?: () => Promise<SavedActivity | null>
}

export function ActivityFormModal({
  isOpen,
  onClose,
  onSaveLive,
  initialLiveActivity,
  prefill,
  householdTimezone,
  childrenProfiles = [],
  isSaving,
  error,
  staleVersionConflict,
  onReloadLatest,
}: ActivityFormModalProps) {
  const isEdit = Boolean(initialLiveActivity)

  const [title, setTitle] = useState(() => initialLiveActivity?.title || prefill?.title || '')
  const [description, setDescription] = useState(
    () => initialLiveActivity?.description || prefill?.description || ''
  )
  const [location, setLocation] = useState(
    () => initialLiveActivity?.location || prefill?.location || ''
  )

  const [liveScheduleKind, setLiveScheduleKind] = useState<'exact_time' | 'date_only' | 'unscheduled'>(() => {
    if (initialLiveActivity) {
      if (initialLiveActivity.scheduled_start) return 'exact_time'
      if (initialLiveActivity.scheduled_date) return 'date_only'
      return 'unscheduled'
    }
    if (prefill?.time) return 'exact_time'
    if (prefill?.date) return 'date_only'
    return 'exact_time'
  })

  const [subjectType, setSubjectType] = useState<SubjectType>(() => {
    if (initialLiveActivity) return initialLiveActivity.subject_type
    return prefill?.subjectType || 'adult'
  })
  const [subjectChildId, setSubjectChildId] = useState<string>(() => {
    if (initialLiveActivity?.subject_child_id) return initialLiveActivity.subject_child_id
    return prefill?.subjectChildId || ''
  })

  const [activityDate, setActivityDate] = useState(() => {
    if (initialLiveActivity) {
      if (initialLiveActivity.scheduled_start) {
        return formatYmdInTimeZone(initialLiveActivity.scheduled_start, householdTimezone)
      }
      if (initialLiveActivity.scheduled_date) {
        return initialLiveActivity.scheduled_date
      }
      return getTodayYmdInTimeZone(householdTimezone)
    }
    if (prefill?.date) return prefill.date
    return getTodayYmdInTimeZone(householdTimezone)
  })

  const [fixedTime, setFixedTime] = useState(() => {
    if (initialLiveActivity?.scheduled_start) {
      return getHhMmInTimeZone(initialLiveActivity.scheduled_start, householdTimezone)
    }
    if (prefill?.time) return prefill.time
    return '08:00'
  })

  const [liveEndTime, setLiveEndTime] = useState(() => {
    if (initialLiveActivity?.scheduled_end) {
      return getHhMmInTimeZone(initialLiveActivity.scheduled_end, householdTimezone)
    }
    if (prefill?.endTime) return prefill.endTime
    return ''
  })

  const [showMoreDetails, setShowMoreDetails] = useState(false)
  const [serverSnapshot, setServerSnapshot] = useState<SavedActivity | null>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const previousFocusRef = useRef<HTMLElement | null>(null)

  useEffect(() => {
    if (!isOpen) return
    previousFocusRef.current = document.activeElement as HTMLElement | null
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isSaving) {
        onClose()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      previousFocusRef.current?.focus?.()
    }
  }, [isOpen, isSaving, onClose])

  const validationErrors = useMemo(() => {
    const errors: Record<string, string> = {}
    if (!title.trim()) {
      errors.title = 'Title is required'
    }
    if (subjectType === 'child' && !subjectChildId) {
      errors.subject = 'Please select a child profile'
    }
    if (liveScheduleKind === 'date_only' && !activityDate) {
      errors.date = 'Date is required'
    }
    if (liveScheduleKind === 'exact_time') {
      if (!activityDate) {
        errors.date = 'Date is required when a start time is set'
      } else if (fixedTime && liveEndTime) {
        const [sH, sM] = fixedTime.split(':').map(Number)
        const [eH, eM] = liveEndTime.split(':').map(Number)
        if (eH * 60 + eM <= sH * 60 + sM) {
          errors.endTime = 'End time must be after start time'
        }
      }
    }
    return errors
  }, [title, subjectType, subjectChildId, liveScheduleKind, activityDate, fixedTime, liveEndTime])

  const isValid = Object.keys(validationErrors).length === 0

  const handleReload = async () => {
    if (!onReloadLatest) return
    const latest = await onReloadLatest()
    if (latest) {
      setServerSnapshot(latest)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValid || isSaving || !onSaveLive) return

    const trimmedTitle = title.trim()
    const trimmedDesc = description.trim()
    const trimmedLoc = location.trim()

    const scheduled_date = liveScheduleKind === 'date_only' ? activityDate : null
    const scheduled_start =
      liveScheduleKind === 'exact_time'
        ? zonedDateTimeToUtcIso(activityDate, fixedTime, householdTimezone)
        : null
    const scheduled_end =
      liveScheduleKind === 'exact_time' && liveEndTime
        ? zonedDateTimeToUtcIso(activityDate, liveEndTime, householdTimezone)
        : null

    if (isEdit && initialLiveActivity) {
      // Partial updates send only changed/present values; explicitly cleared optional fields use clear_fields.
      const clear_fields: string[] = []
      if (!trimmedDesc && initialLiveActivity.description) {
        clear_fields.push('description')
      }
      if (!trimmedLoc && initialLiveActivity.location) {
        clear_fields.push('location')
      }
      if (liveScheduleKind === 'unscheduled') {
        if (
          initialLiveActivity.scheduled_date ||
          initialLiveActivity.scheduled_start ||
          initialLiveActivity.scheduled_end
        ) {
          clear_fields.push('schedule')
        }
      } else if (liveScheduleKind === 'date_only') {
        if (initialLiveActivity.scheduled_start) clear_fields.push('scheduled_start')
        if (initialLiveActivity.scheduled_end) clear_fields.push('scheduled_end')
      } else if (liveScheduleKind === 'exact_time') {
        if (initialLiveActivity.scheduled_date) clear_fields.push('scheduled_date')
        if (!liveEndTime && initialLiveActivity.scheduled_end) {
          clear_fields.push('scheduled_end')
        }
      }

      const updatePayload: ManualUpdateActivityPayload = {
        expected_version: initialLiveActivity.version,
        title: trimmedTitle,
        description: trimmedDesc ? trimmedDesc : undefined,
        location: trimmedLoc ? trimmedLoc : undefined,
        scheduled_date: scheduled_date ?? undefined,
        scheduled_start: scheduled_start ?? undefined,
        scheduled_end: scheduled_end ?? undefined,
        clear_fields: clear_fields.length > 0 ? clear_fields : undefined,
      }
      await onSaveLive({ isEdit: true, updatePayload })
    } else {
      const createPayload: ManualCreateActivityPayload = {
        title: trimmedTitle,
        description: trimmedDesc || null,
        location: trimmedLoc || null,
        subject_type: subjectType,
        subject_child_id: subjectType === 'child' ? subjectChildId : null,
        scheduled_date,
        scheduled_start,
        scheduled_end,
      }
      await onSaveLive({ isEdit: false, createPayload })
    }
  }

  if (!isOpen) return null

  return (
    <div
      className="bw-details-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="form-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSaving) {
          onClose()
        }
      }}
    >
      <div className="bw-form-panel" ref={panelRef}>
        <div className="bw-details-header">
          <div>
            <span className="bw-details-label">
              {isEdit ? 'Edit Schedule Item' : 'New Schedule Item'}
            </span>
            <h2 id="form-modal-title" className="bw-details-title">
              {isEdit ? 'Edit Activity' : 'Add Activity'}
            </h2>
          </div>
          <button
            type="button"
            className="bw-details-close-btn"
            onClick={onClose}
            disabled={isSaving}
            aria-label="Close"
          >
            ✕
          </button>
        </div>

        {staleVersionConflict && (
          <div className="bw-stale-alert" role="alert">
            <div className="bw-stale-alert-title">Concurrency Conflict (409)</div>
            <p className="bw-stale-alert-desc">
              Someone else updated this activity while you were editing it. Your edits are preserved below so you can compare and decide what to keep.
            </p>
            {onReloadLatest && (
              <button
                type="button"
                className="bw-stale-reload-btn"
                onClick={handleReload}
              >
                Reload latest saved version
              </button>
            )}
          </div>
        )}

        {serverSnapshot && (
          <div className="bw-server-snapshot-box" role="region" aria-label="Latest saved version on server">
            <div className="bw-server-snapshot-title">
              <span>Latest saved on server (v{serverSnapshot.version})</span>
              <button
                type="button"
                className="bw-server-snapshot-dismiss"
                onClick={() => setServerSnapshot(null)}
              >
                Dismiss comparison
              </button>
            </div>
            <div className="bw-server-snapshot-details">
              <div><strong>Title:</strong> {serverSnapshot.title}</div>
              <div>
                <strong>Schedule:</strong>{' '}
                {serverSnapshot.scheduled_start
                  ? `${formatYmdInTimeZone(serverSnapshot.scheduled_start, householdTimezone)} ${getHhMmInTimeZone(serverSnapshot.scheduled_start, householdTimezone)}`
                  : serverSnapshot.scheduled_date
                    ? `${serverSnapshot.scheduled_date} (Time not set)`
                    : 'No date yet'}
              </div>
              {serverSnapshot.description && <div><strong>Notes:</strong> {serverSnapshot.description}</div>}
              {serverSnapshot.location && <div><strong>Location:</strong> {serverSnapshot.location}</div>}
            </div>
            <p className="bw-server-snapshot-note">
              Review your unsaved edits in the form below, make any adjustments needed, and press &quot;Save changes&quot; to apply.
            </p>
          </div>
        )}

        {error && !staleVersionConflict && (
          <div className="bw-form-error-banner" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="bw-activity-form">
          <div className="bw-form-field">
            <label htmlFor="act-title" className="bw-form-label">
              Title <span className="bw-required">*</span>
            </label>
            <input
              id="act-title"
              type="text"
              className={`bw-form-input ${validationErrors.title ? 'error' : ''}`}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Morning neighborhood walk"
              maxLength={200}
              aria-invalid={Boolean(validationErrors.title)}
              aria-describedby={validationErrors.title ? 'act-title-error' : undefined}
              autoFocus
            />
            {validationErrors.title && (
              <span id="act-title-error" className="bw-field-error">
                {validationErrors.title}
              </span>
            )}
          </div>

          <div className="bw-form-row">
            <div className="bw-form-field">
              <label htmlFor="act-date" className="bw-form-label">
                Date
              </label>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                <input
                  id="act-date"
                  type="date"
                  className={`bw-form-input ${validationErrors.date ? 'error' : ''}`}
                  value={liveScheduleKind === 'unscheduled' ? '' : activityDate}
                  aria-invalid={Boolean(validationErrors.date)}
                  aria-describedby={validationErrors.date ? 'act-date-error' : undefined}
                  onChange={(e) => {
                    const val = e.target.value
                    setActivityDate(val)
                    if (!val) {
                      setLiveScheduleKind('unscheduled')
                      setFixedTime('')
                      setLiveEndTime('')
                    } else if (fixedTime) {
                      setLiveScheduleKind('exact_time')
                    } else {
                      setLiveScheduleKind('date_only')
                    }
                  }}
                />
                {liveScheduleKind !== 'unscheduled' && (
                  <button
                    type="button"
                    className="bw-timing-btn"
                    onClick={() => {
                      setActivityDate('')
                      setFixedTime('')
                      setLiveEndTime('')
                      setLiveScheduleKind('unscheduled')
                    }}
                  >
                    No date yet
                  </button>
                )}
              </div>
              {validationErrors.date && (
                <span id="act-date-error" className="bw-field-error">
                  {validationErrors.date}
                </span>
              )}
            </div>

            <div className="bw-form-field">
              <label htmlFor="act-time" className="bw-form-label">
                Time (optional)
              </label>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                <input
                  id="act-time"
                  type="time"
                  className="bw-form-input"
                  value={liveScheduleKind === 'exact_time' ? fixedTime : ''}
                  disabled={liveScheduleKind === 'unscheduled'}
                  onChange={(e) => {
                    const val = e.target.value
                    setFixedTime(val)
                    if (val) {
                      setLiveScheduleKind('exact_time')
                    } else {
                      setLiveEndTime('')
                      setLiveScheduleKind(activityDate ? 'date_only' : 'unscheduled')
                    }
                  }}
                />
                {liveScheduleKind === 'date_only' && (
                  <span className="bw-form-hint" style={{ whiteSpace: 'nowrap' }}>
                    Time not set
                  </span>
                )}
              </div>
            </div>
          </div>

          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '12px',
              fontSize: '0.8125rem',
              color: 'var(--bw-color-text-muted, #B4B8B2)',
            }}
          >
            <span>
              Visible to {subjectType === 'child' ? 'selected child & household' : 'household'} ({householdTimezone})
            </span>
            <button
              type="button"
              className="bw-timing-btn"
              aria-expanded={showMoreDetails}
              onClick={() => setShowMoreDetails((v) => !v)}
            >
              {showMoreDetails ? 'Fewer details' : 'More details'}
            </button>
          </div>

          {showMoreDetails && (
            <>
              <div className="bw-form-field">
                <label htmlFor="act-desc" className="bw-form-label">
                  Notes
                </label>
                <textarea
                  id="act-desc"
                  rows={2}
                  className="bw-form-textarea"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  maxLength={2000}
                  placeholder="Optional notes or details..."
                />
              </div>

              {liveScheduleKind === 'exact_time' && (
                <div className="bw-form-field">
                  <label htmlFor="act-end-time" className="bw-form-label">
                    End time (optional)
                  </label>
                  <input
                    id="act-end-time"
                    type="time"
                    className={`bw-form-input ${validationErrors.endTime ? 'error' : ''}`}
                    value={liveEndTime}
                    aria-invalid={Boolean(validationErrors.endTime)}
                    aria-describedby={validationErrors.endTime ? 'act-end-time-error' : undefined}
                    onChange={(e) => setLiveEndTime(e.target.value)}
                  />
                  {validationErrors.endTime && (
                    <span id="act-end-time-error" className="bw-field-error">
                      {validationErrors.endTime}
                    </span>
                  )}
                </div>
              )}

              <div className="bw-form-field">
                <label htmlFor="act-loc" className="bw-form-label">
                  Location (Optional)
                </label>
                <input
                  id="act-loc"
                  type="text"
                  className="bw-form-input"
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  maxLength={200}
                  placeholder="e.g. Community Center or Home"
                />
              </div>

              {!isEdit && childrenProfiles.length > 0 && (
                <div className="bw-form-row">
                  <div className="bw-form-field">
                    <label htmlFor="act-subject-type" className="bw-form-label">
                      For whom
                    </label>
                    <select
                      id="act-subject-type"
                      className="bw-form-select"
                      value={subjectType}
                      onChange={(e) => {
                        const next = e.target.value as SubjectType
                        setSubjectType(next)
                        if (next === 'adult') setSubjectChildId('')
                      }}
                    >
                      <option value="adult">Yourself (Adult)</option>
                      <option value="child">Managed child profile</option>
                    </select>
                  </div>

                  {subjectType === 'child' && (
                    <div className="bw-form-field">
                      <label htmlFor="act-subject-child" className="bw-form-label">
                        Child profile <span className="bw-required">*</span>
                      </label>
                      <select
                        id="act-subject-child"
                        className={`bw-form-select ${validationErrors.subject ? 'error' : ''}`}
                        value={subjectChildId}
                        aria-invalid={Boolean(validationErrors.subject)}
                        aria-describedby={validationErrors.subject ? 'act-subject-child-error' : undefined}
                        onChange={(e) => setSubjectChildId(e.target.value)}
                      >
                        <option value="">Select child…</option>
                        {childrenProfiles.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.display_name}
                          </option>
                        ))}
                      </select>
                      {validationErrors.subject && (
                        <span id="act-subject-child-error" className="bw-field-error">
                          {validationErrors.subject}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              )}
            </>
          )}

          <div className="bw-form-footer">
            <button
              type="button"
              className="bw-form-btn-cancel"
              onClick={onClose}
              disabled={isSaving}
            >
              Cancel
            </button>
            <Button
              type="submit"
              variant="primary"
              disabled={!isValid || isSaving || staleVersionConflict}
            >
              {isSaving ? 'Saving…' : isEdit ? 'Save changes' : 'Add activity'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
