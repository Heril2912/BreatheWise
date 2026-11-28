import { useState, useMemo, useEffect, useRef } from 'react'
import {
  type Activity,
  type ActivityPriority,
  type ActivityFlexibility,
  type ActivityVisibility,
  type CreateActivityInput,
  type UpdateActivityInput,
  FIXTURE_MEMBERS,
} from '../../api/planner'
import {
  type SavedActivity,
  type ManualCreateActivityPayload,
  type ManualUpdateActivityPayload,
  type SubjectType,
} from '../../api/assistant'
import { type MemberDirectoryEntry, type ChildProfileSummary } from '../../api/households'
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
  date?: string // YYYY-MM-DD
  time?: string // HH:MM
  endTime?: string // HH:MM
  durationMinutes?: number
  priority?: ActivityPriority
  flexibility?: ActivityFlexibility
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
  onSaveFixture?: (input: CreateActivityInput | UpdateActivityInput, isEdit: boolean) => Promise<void>
  onSaveLive?: (data: LiveActivitySaveData) => Promise<void>
  initialFixtureActivity?: Activity | null
  initialLiveActivity?: SavedActivity | null
  prefill?: ActivityFormPrefill | null
  householdId: string
  currentUserId: string
  householdTimezone: string
  members?: MemberDirectoryEntry[]
  childrenProfiles?: ChildProfileSummary[]
  isFixtureMode: boolean
  isSaving: boolean
  error: string | null
  staleVersionConflict: boolean
  onReloadLatest?: () => Promise<Activity | SavedActivity | null>
}

export function ActivityFormModal({
  isOpen,
  onClose,
  onSaveFixture,
  onSaveLive,
  initialFixtureActivity,
  initialLiveActivity,
  prefill,
  householdId,
  currentUserId,
  householdTimezone,
  members = [],
  childrenProfiles = [],
  isFixtureMode,
  isSaving,
  error,
  staleVersionConflict,
  onReloadLatest,
}: ActivityFormModalProps) {
  const isEdit = Boolean(initialFixtureActivity || initialLiveActivity)

  // Live vs fixture initialization
  const [title, setTitle] = useState(
    () => initialLiveActivity?.title || initialFixtureActivity?.title || prefill?.title || ''
  )
  const [description, setDescription] = useState(
    () =>
      initialLiveActivity?.description ||
      initialFixtureActivity?.description ||
      prefill?.description ||
      ''
  )
  const [location, setLocation] = useState(
    () => initialLiveActivity?.location || initialFixtureActivity?.location || prefill?.location || ''
  )

  // Live schedule mode: exact_time | date_only | unscheduled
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

  // Subject in live mode
  const [subjectType, setSubjectType] = useState<SubjectType>(() => {
    if (initialLiveActivity) return initialLiveActivity.subject_type
    return prefill?.subjectType || 'adult'
  })
  const [subjectChildId, setSubjectChildId] = useState<string>(() => {
    if (initialLiveActivity?.subject_child_id) return initialLiveActivity.subject_child_id
    return prefill?.subjectChildId || ''
  })

  // Fixture timing mode
  const [timingKind, setTimingKind] = useState<'fixed' | 'window'>(() => {
    if (initialFixtureActivity) return initialFixtureActivity.timing.kind
    return 'fixed'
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
    if (initialFixtureActivity) {
      const iso =
        initialFixtureActivity.timing.kind === 'fixed'
          ? initialFixtureActivity.timing.start
          : initialFixtureActivity.timing.earliestStart
      return formatYmdInTimeZone(iso, householdTimezone)
    }
    if (prefill?.date) return prefill.date
    return getTodayYmdInTimeZone(householdTimezone)
  })

  const [fixedTime, setFixedTime] = useState(() => {
    if (initialLiveActivity?.scheduled_start) {
      return getHhMmInTimeZone(initialLiveActivity.scheduled_start, householdTimezone)
    }
    if (initialFixtureActivity && initialFixtureActivity.timing.kind === 'fixed') {
      return getHhMmInTimeZone(initialFixtureActivity.timing.start, householdTimezone)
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

  const [earliestTime, setEarliestTime] = useState(() => {
    if (initialFixtureActivity && initialFixtureActivity.timing.kind === 'window') {
      return getHhMmInTimeZone(initialFixtureActivity.timing.earliestStart, householdTimezone)
    }
    return '09:00'
  })

  const [latestTime, setLatestTime] = useState(() => {
    if (initialFixtureActivity && initialFixtureActivity.timing.kind === 'window') {
      return getHhMmInTimeZone(initialFixtureActivity.timing.latestEnd, householdTimezone)
    }
    return '12:00'
  })

  const [durationMinutes, setDurationMinutes] = useState<number>(() => {
    return initialFixtureActivity?.durationMinutes || prefill?.durationMinutes || 45
  })
  const [priority, setPriority] = useState<ActivityPriority>(() => {
    return initialFixtureActivity?.priority || prefill?.priority || 'normal'
  })
  const [flexibility, setFlexibility] = useState<ActivityFlexibility>(() => {
    return (
      initialFixtureActivity?.flexibility ||
      prefill?.flexibility ||
      (timingKind === 'window' ? 'movable' : 'locked')
    )
  })
  const [desiredMemberId, setDesiredMemberId] = useState<string>(() => {
    return initialFixtureActivity?.desiredResponsibleMemberId || ''
  })
  const [visibility, setVisibility] = useState<ActivityVisibility>(() => {
    return initialFixtureActivity?.visibility || 'household'
  })
  const [selectedMembers, setSelectedMembers] = useState<string[]>(() => {
    return initialFixtureActivity?.selectedMemberIds || []
  })
  const [allowMatching, setAllowMatching] = useState(() => {
    return initialFixtureActivity ? initialFixtureActivity.allowMatching : true
  })

  const [showMoreDetails, setShowMoreDetails] = useState(false)
  // Comparison snapshot when reloaded after 409 conflict
  const [serverSnapshot, setServerSnapshot] = useState<Activity | SavedActivity | null>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!isOpen) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !isSaving) {
        onClose()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isOpen, isSaving, onClose])

  const memberOptions = useMemo(() => {
    if (members.length > 0) {
      return members.map((m) => ({ id: m.user_id, displayName: m.display_name }))
    }
    return FIXTURE_MEMBERS.map((m) => ({ id: m.id, displayName: m.displayName }))
  }, [members])

  const validationErrors = useMemo(() => {
    const errors: Record<string, string> = {}
    if (!title.trim()) {
      errors.title = 'Title is required'
    }

    if (isFixtureMode) {
      if (durationMinutes <= 0 || isNaN(durationMinutes)) {
        errors.duration = 'Duration must be greater than 0 minutes'
      }
      if (timingKind === 'window') {
        if (!earliestTime || !latestTime) {
          errors.window = 'Earliest start and latest end times are required'
        } else {
          const [eH, eM] = earliestTime.split(':').map(Number)
          const [lH, lM] = latestTime.split(':').map(Number)
          const windowSpan = lH * 60 + lM - (eH * 60 + eM)
          if (windowSpan <= 0) {
            errors.window = 'Latest end time must be later than earliest start time'
          } else if (durationMinutes > windowSpan) {
            errors.duration = `Activity duration (${durationMinutes}m) exceeds the allowed window (${windowSpan}m)`
          }
        }
      }
      if (visibility === 'selected' && selectedMembers.length === 0) {
        errors.selectedMembers = 'Please select at least one household member'
      }
    } else {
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
    }

    return errors
  }, [
    title,
    isFixtureMode,
    durationMinutes,
    timingKind,
    earliestTime,
    latestTime,
    visibility,
    selectedMembers,
    subjectType,
    subjectChildId,
    liveScheduleKind,
    activityDate,
    fixedTime,
    liveEndTime,
  ])

  const isValid = Object.keys(validationErrors).length === 0

  const handleMemberToggle = (id: string) => {
    setSelectedMembers((prev) =>
      prev.includes(id) ? prev.filter((m) => m !== id) : [...prev, id]
    )
  }

  const handleReload = async () => {
    if (!onReloadLatest) return
    const latest = await onReloadLatest()
    if (latest) {
      setServerSnapshot(latest)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValid || isSaving) return

    if (isFixtureMode && onSaveFixture) {
      const timing =
        timingKind === 'fixed'
          ? {
              kind: 'fixed' as const,
              start: zonedDateTimeToUtcIso(activityDate, fixedTime, householdTimezone),
            }
          : {
              kind: 'window' as const,
              earliestStart: zonedDateTimeToUtcIso(activityDate, earliestTime, householdTimezone),
              latestEnd: zonedDateTimeToUtcIso(activityDate, latestTime, householdTimezone),
            }

      if (isEdit && initialFixtureActivity) {
        const updatePayload: UpdateActivityInput = {
          title: title.trim(),
          description: description.trim(),
          desiredResponsibleMemberId: desiredMemberId || null,
          timing,
          durationMinutes,
          priority,
          flexibility,
          location: location.trim() || undefined,
          visibility,
          selectedMemberIds: visibility === 'selected' ? selectedMembers : undefined,
          allowMatching,
        }
        await onSaveFixture(updatePayload, true)
      } else {
        const createPayload: CreateActivityInput = {
          householdId,
          ownerId: currentUserId,
          title: title.trim(),
          description: description.trim(),
          desiredResponsibleMemberId: desiredMemberId || null,
          acceptedAssigneeId: desiredMemberId === currentUserId ? currentUserId : null,
          timing,
          durationMinutes,
          priority,
          flexibility,
          location: location.trim() || undefined,
          visibility,
          selectedMemberIds: visibility === 'selected' ? selectedMembers : undefined,
          allowMatching,
        }
        await onSaveFixture(createPayload, false)
      }
      return
    }

    if (!isFixtureMode && onSaveLive) {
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

        {/* Stale version conflict prompt */}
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

        {/* Comparison view if server snapshot was reloaded */}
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
              {'timing' in serverSnapshot ? (
                <div>
                  <strong>Timing:</strong>{' '}
                  {serverSnapshot.timing.kind === 'fixed' ? 'Fixed' : 'Window'} ({serverSnapshot.durationMinutes}m)
                </div>
              ) : (
                <div>
                  <strong>Schedule:</strong>{' '}
                  {serverSnapshot.scheduled_start
                    ? `${formatYmdInTimeZone(serverSnapshot.scheduled_start, householdTimezone)} ${getHhMmInTimeZone(serverSnapshot.scheduled_start, householdTimezone)}`
                    : serverSnapshot.scheduled_date
                      ? `${serverSnapshot.scheduled_date} (Time not set)`
                      : 'No date yet'}
                </div>
              )}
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
          {/* Title */}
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
              autoFocus
            />
            {validationErrors.title && (
              <span className="bw-field-error">{validationErrors.title}</span>
            )}
          </div>

          {!isFixtureMode ? (
            <>
              <div className="bw-form-row">
                <div className="bw-form-field">
                  <label htmlFor="act-date" className="bw-form-label">
                    Date
                  </label>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <input
                      id="act-date"
                      type="date"
                      className="bw-form-input"
                      value={liveScheduleKind === 'unscheduled' ? '' : activityDate}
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
                    <span className="bw-field-error">{validationErrors.date}</span>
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
                  color: '#9fb0a2',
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
                        onChange={(e) => setLiveEndTime(e.target.value)}
                      />
                      {validationErrors.endTime && (
                        <span className="bw-field-error">{validationErrors.endTime}</span>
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
                            className="bw-form-select"
                            value={subjectChildId}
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
                            <span className="bw-field-error">{validationErrors.subject}</span>
                          )}
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </>
          ) : (
            <>
              {/* Fixture Timing Type Selector */}
              <div className="bw-form-field">
                <span className="bw-form-label">Timing Type</span>
                <div className="bw-timing-toggle-group">
                  <button
                    type="button"
                    className={`bw-timing-btn ${timingKind === 'fixed' ? 'active' : ''}`}
                    onClick={() => {
                      setTimingKind('fixed')
                      setFlexibility('locked')
                    }}
                  >
                    Fixed Time
                  </button>
                  <button
                    type="button"
                    className={`bw-timing-btn ${timingKind === 'window' ? 'active' : ''}`}
                    onClick={() => {
                      setTimingKind('window')
                      setFlexibility('movable')
                    }}
                  >
                    Flexible Window
                  </button>
                </div>
              </div>

              <div className="bw-form-row">
                <div className="bw-form-field">
                  <label htmlFor="act-date" className="bw-form-label">
                    Date
                  </label>
                  <input
                    id="act-date"
                    type="date"
                    className="bw-form-input"
                    value={activityDate}
                    onChange={(e) => setActivityDate(e.target.value)}
                  />
                </div>

                {timingKind === 'fixed' ? (
                  <div className="bw-form-field">
                    <label htmlFor="act-time" className="bw-form-label">
                      Start Time
                    </label>
                    <input
                      id="act-time"
                      type="time"
                      className="bw-form-input"
                      value={fixedTime}
                      onChange={(e) => setFixedTime(e.target.value)}
                    />
                  </div>
                ) : (
                  <>
                    <div className="bw-form-field">
                      <label htmlFor="act-earliest" className="bw-form-label">
                        Earliest Start
                      </label>
                      <input
                        id="act-earliest"
                        type="time"
                        className="bw-form-input"
                        value={earliestTime}
                        onChange={(e) => setEarliestTime(e.target.value)}
                      />
                    </div>
                    <div className="bw-form-field">
                      <label htmlFor="act-latest" className="bw-form-label">
                        Latest End
                      </label>
                      <input
                        id="act-latest"
                        type="time"
                        className="bw-form-input"
                        value={latestTime}
                        onChange={(e) => setLatestTime(e.target.value)}
                      />
                    </div>
                  </>
                )}
              </div>
              {validationErrors.window && (
                <span className="bw-field-error">{validationErrors.window}</span>
              )}

              <div className="bw-form-row">
                <div className="bw-form-field">
                  <label htmlFor="act-duration" className="bw-form-label">
                    Duration (minutes) <span className="bw-required">*</span>
                  </label>
                  <input
                    id="act-duration"
                    type="number"
                    min="5"
                    step="5"
                    className={`bw-form-input ${validationErrors.duration ? 'error' : ''}`}
                    value={durationMinutes}
                    onChange={(e) => setDurationMinutes(Number(e.target.value))}
                  />
                  {validationErrors.duration && (
                    <span className="bw-field-error">{validationErrors.duration}</span>
                  )}
                </div>

                <div className="bw-form-field">
                  <label htmlFor="act-priority" className="bw-form-label">
                    Priority
                  </label>
                  <select
                    id="act-priority"
                    className="bw-form-select"
                    value={priority}
                    onChange={(e) => setPriority(e.target.value as ActivityPriority)}
                  >
                    <option value="low">Low</option>
                    <option value="normal">Normal</option>
                    <option value="high">High</option>
                    <option value="essential">Essential (Needs someone)</option>
                  </select>
                </div>
              </div>

              <div className="bw-form-row">
                <div className="bw-form-field">
                  <label htmlFor="act-flex" className="bw-form-label">
                    Flexibility
                  </label>
                  <select
                    id="act-flex"
                    className="bw-form-select"
                    value={flexibility}
                    onChange={(e) => setFlexibility(e.target.value as ActivityFlexibility)}
                  >
                    <option value="locked">Locked (Strict timing)</option>
                    <option value="movable">Movable (Can shift within window)</option>
                  </select>
                </div>

                <div className="bw-form-field">
                  <label htmlFor="act-desired" className="bw-form-label">
                    Desired Responsible Member
                  </label>
                  <select
                    id="act-desired"
                    className="bw-form-select"
                    value={desiredMemberId}
                    onChange={(e) => setDesiredMemberId(e.target.value)}
                  >
                    <option value="">No preference / Unassigned</option>
                    {memberOptions.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.displayName} {m.id === currentUserId ? '(You)' : ''}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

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
                  placeholder="e.g. Community Center or Home"
                />
              </div>

              <div className="bw-form-field">
                <span className="bw-form-label">Visibility</span>
                <div className="bw-visibility-radios">
                  <label className="bw-radio-label">
                    <input
                      type="radio"
                      name="visibility"
                      value="household"
                      checked={visibility === 'household'}
                      onChange={() => setVisibility('household')}
                    />
                    Whole Household (All members can view details)
                  </label>
                  <label className="bw-radio-label">
                    <input
                      type="radio"
                      name="visibility"
                      value="selected"
                      checked={visibility === 'selected'}
                      onChange={() => setVisibility('selected')}
                    />
                    Selected Members Only (Others see &quot;Busy&quot;)
                  </label>
                  <label className="bw-radio-label">
                    <input
                      type="radio"
                      name="visibility"
                      value="private"
                      checked={visibility === 'private'}
                      onChange={() => setVisibility('private')}
                    />
                    Private to Me (Everyone else sees &quot;Busy&quot;)
                  </label>
                </div>
              </div>

              {visibility === 'selected' && (
                <div className="bw-form-field">
                  <span className="bw-form-label">Select Members with Access</span>
                  <div className="bw-member-picker-grid">
                    {memberOptions
                      .filter((m) => m.id !== currentUserId)
                      .map((m) => (
                        <label key={m.id} className="bw-checkbox-label">
                          <input
                            type="checkbox"
                            checked={selectedMembers.includes(m.id)}
                            onChange={() => handleMemberToggle(m.id)}
                          />
                          {m.displayName}
                        </label>
                      ))}
                  </div>
                  {validationErrors.selectedMembers && (
                    <span className="bw-field-error">{validationErrors.selectedMembers}</span>
                  )}
                </div>
              )}

              <div className="bw-matching-box">
                <label className="bw-checkbox-label-bold">
                  <input
                    type="checkbox"
                    checked={allowMatching}
                    onChange={(e) => setAllowMatching(e.target.checked)}
                  />
                  Allow this activity to be used for matching
                </label>
                <p className="bw-matching-explain">
                  Permits the schedule optimizer to pair or coordinate this errand alongside compatible family routines.
                </p>
              </div>
            </>
          )}

          {/* Form Actions */}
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
