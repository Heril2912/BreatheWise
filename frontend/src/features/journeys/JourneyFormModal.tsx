import { useState, useMemo } from 'react'
import {
  type Journey,
  type JourneyMode,
  type JourneyVisibility,
  type CreateJourneyInput,
  type UpdateJourneyInput,
} from '../../api/journeys'
import { FIXTURE_MEMBERS } from '../../api/planner'
import { type MemberDirectoryEntry } from '../../api/households'
import {
  formatYmdInTimeZone,
  getHhMmInTimeZone,
  getTodayYmdInTimeZone,
  zonedDateTimeToUtcIso,
} from '../../shared/dateTime'
import { Button } from '../../components/Button'

interface JourneyFormModalProps {
  isOpen: boolean
  onClose: () => void
  onSave: (input: CreateJourneyInput | UpdateJourneyInput, isEdit: boolean) => Promise<void>
  initialJourney?: Journey | null
  householdId: string
  householdTimezone?: string
  currentUserId: string
  members?: MemberDirectoryEntry[]
  isFixture?: boolean
  isSaving: boolean
  error: string | null
  staleVersionConflict: boolean
  onReloadLatest?: () => Promise<void>
}

export function JourneyFormModal({
  isOpen,
  onClose,
  onSave,
  initialJourney,
  householdId,
  householdTimezone = 'UTC',
  currentUserId,
  members = [],
  isFixture = false,
  isSaving,
  error,
  staleVersionConflict,
  onReloadLatest,
}: JourneyFormModalProps) {
  const isEdit = Boolean(initialJourney)
  const memberOptions =
    members.length > 0
      ? members.map((m) => ({ id: m.user_id, displayName: m.display_name }))
      : isFixture
        ? FIXTURE_MEMBERS.map((m) => ({ id: m.id, displayName: m.displayName }))
        : []

  // Fields
  const [title, setTitle] = useState(() => initialJourney?.title || '')
  const [departureDate, setDepartureDate] = useState(() => {
    if (initialJourney) {
      return formatYmdInTimeZone(initialJourney.departureTime, householdTimezone)
    }
    return getTodayYmdInTimeZone(householdTimezone)
  })

  const [departureTime, setDepartureTime] = useState(() => {
    if (initialJourney) {
      return getHhMmInTimeZone(initialJourney.departureTime, householdTimezone)
    }
    return '08:30'
  })

  const [origin, setOrigin] = useState(() => initialJourney?.origin || '')
  const [destination, setDestination] = useState(() => initialJourney?.destination || '')
  const [mode, setMode] = useState<JourneyMode>(() => initialJourney?.mode || 'walk')
  const [distanceKmStr, setDistanceKmStr] = useState<string>(() => {
    if (initialJourney?.distanceKm !== undefined) {
      return String(initialJourney.distanceKm)
    }
    return ''
  })
  const [notes, setNotes] = useState(() => initialJourney?.notes || '')
  const [visibility, setVisibility] = useState<JourneyVisibility>(() => initialJourney?.visibility || 'household')
  const [selectedMembers, setSelectedMembers] = useState<string[]>(() => initialJourney?.selectedMemberIds || [])

  // Comparison snapshot when reloaded after concurrency conflict
  const [serverVersionSnapshot, setServerVersionSnapshot] = useState<Journey | null>(null)

  // Validation
  const validationErrors = useMemo(() => {
    const errors: Record<string, string> = {}

    if (!title.trim()) {
      errors.title = 'Title is required'
    }
    if (!departureDate || !departureTime) {
      errors.dateTime = 'Departure date and time are required'
    }
    if (!origin.trim()) {
      errors.origin = 'Origin location is required'
    }
    if (!destination.trim()) {
      errors.destination = 'Destination is required'
    }

    if (distanceKmStr.trim() !== '') {
      const dist = Number(distanceKmStr)
      if (isNaN(dist) || dist <= 0) {
        errors.distance = 'Distance must be a positive number (> 0 km)'
      } else if (dist > 1000) {
        errors.distance = 'Distance must be at most 1000 km'
      }
    }

    if (visibility === 'selected' && selectedMembers.length === 0) {
      errors.selectedMembers = 'Please select at least one household member'
    }

    return errors
  }, [title, departureDate, departureTime, origin, destination, distanceKmStr, visibility, selectedMembers])

  const isValid = Object.keys(validationErrors).length === 0

  const handleMemberToggle = (id: string) => {
    setSelectedMembers((prev) =>
      prev.includes(id) ? prev.filter((m) => m !== id) : [...prev, id]
    )
  }

  const handleReload = async () => {
    if (onReloadLatest) {
      await onReloadLatest()
      if (initialJourney) {
        setServerVersionSnapshot(initialJourney)
      }
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValid || isSaving) return

    const departureIso = zonedDateTimeToUtcIso(departureDate, departureTime, householdTimezone)

    const parsedDistance = distanceKmStr.trim() !== '' ? Number(distanceKmStr) : undefined

    if (isEdit && initialJourney) {
      const updatePayload: UpdateJourneyInput = {
        title: title.trim(),
        departureTime: departureIso,
        origin: origin.trim(),
        destination: destination.trim(),
        mode,
        distanceKm: parsedDistance,
        notes: notes.trim() || undefined,
        visibility,
        selectedMemberIds: visibility === 'selected' ? selectedMembers : undefined,
      }
      await onSave(updatePayload, true)
    } else {
      const createPayload: CreateJourneyInput = {
        householdId,
        ownerId: currentUserId,
        title: title.trim(),
        departureTime: departureIso,
        origin: origin.trim(),
        destination: destination.trim(),
        mode,
        distanceKm: parsedDistance,
        notes: notes.trim() || undefined,
        visibility,
        selectedMemberIds: visibility === 'selected' ? selectedMembers : undefined,
      }
      await onSave(createPayload, false)
    }
  }

  if (!isOpen) return null

  return (
    <div
      className="bw-details-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="journey-form-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !isSaving) {
          onClose()
        }
      }}
    >
      <div className="bw-form-panel">
        <div className="bw-details-header">
          <div>
            <span className="bw-details-label">
              {isEdit ? 'Edit Journey Record' : 'New Journey Record'}
            </span>
            <h2 id="journey-form-title" className="bw-details-title">
              {isEdit ? 'Edit Trip' : 'Log a Trip'}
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

        {/* Notice of manual entry */}
        <div className="bw-journey-modal-note">
          <span aria-hidden="true">ℹ</span>
          <span>
            BreatheWise does not connect to live routing APIs or map providers. You enter origin, destination, and distance manually.
          </span>
        </div>

        {/* Stale version conflict prompt */}
        {staleVersionConflict && (
          <div className="bw-stale-alert" role="alert">
            <div className="bw-stale-alert-title">⚠ Concurrency Conflict</div>
            <p className="bw-stale-alert-desc">
              Someone else updated this trip while you were editing it. Your edits are preserved below so you can compare and decide what to keep.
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
        {serverVersionSnapshot && (
          <div className="bw-server-snapshot-box" role="region" aria-label="Latest saved version on server">
            <div className="bw-server-snapshot-title">
              <span>Latest saved on server (v{serverVersionSnapshot.version})</span>
              <button
                type="button"
                className="bw-server-snapshot-dismiss"
                onClick={() => setServerVersionSnapshot(null)}
              >
                Dismiss comparison
              </button>
            </div>
            <div className="bw-server-snapshot-details">
              <div><strong>Title:</strong> {serverVersionSnapshot.title}</div>
              <div><strong>Route:</strong> {serverVersionSnapshot.origin} → {serverVersionSnapshot.destination}</div>
              <div><strong>Mode:</strong> {serverVersionSnapshot.mode} {serverVersionSnapshot.distanceKm ? `(${serverVersionSnapshot.distanceKm} km)` : ''}</div>
              {serverVersionSnapshot.notes && <div><strong>Notes:</strong> {serverVersionSnapshot.notes}</div>}
            </div>
            <p className="bw-server-snapshot-note">
              Review your unsaved edits in the form below, make any adjustments needed, and press &quot;Save changes&quot; to apply.
            </p>
          </div>
        )}

        {/* Error message */}
        {error && !staleVersionConflict && (
          <div className="bw-form-error-banner" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="bw-activity-form">
          {/* Title */}
          <div className="bw-form-field">
            <label htmlFor="jrn-title" className="bw-form-label">
              Trip Title <span className="bw-required">*</span>
            </label>
            <input
              id="jrn-title"
              type="text"
              className={`bw-form-input ${validationErrors.title ? 'error' : ''}`}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Morning commute to school"
              autoFocus
            />
            {validationErrors.title && (
              <span className="bw-field-error">{validationErrors.title}</span>
            )}
          </div>

          {/* Date & Time */}
          <div className="bw-form-row">
            <div className="bw-form-field">
              <label htmlFor="jrn-date" className="bw-form-label">
                Date <span className="bw-required">*</span>
              </label>
              <input
                id="jrn-date"
                type="date"
                className="bw-form-input"
                value={departureDate}
                onChange={(e) => setDepartureDate(e.target.value)}
              />
            </div>

            <div className="bw-form-field">
              <label htmlFor="jrn-time" className="bw-form-label">
                Departure Time <span className="bw-required">*</span>
              </label>
              <input
                id="jrn-time"
                type="time"
                className="bw-form-input"
                value={departureTime}
                onChange={(e) => setDepartureTime(e.target.value)}
              />
            </div>
          </div>
          {validationErrors.dateTime && (
            <span className="bw-field-error">{validationErrors.dateTime}</span>
          )}

          {/* Origin & Destination */}
          <div className="bw-form-row">
            <div className="bw-form-field">
              <label htmlFor="jrn-origin" className="bw-form-label">
                Origin <span className="bw-required">*</span>
              </label>
              <input
                id="jrn-origin"
                type="text"
                className={`bw-form-input ${validationErrors.origin ? 'error' : ''}`}
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                placeholder="e.g. Home"
              />
              {validationErrors.origin && (
                <span className="bw-field-error">{validationErrors.origin}</span>
              )}
            </div>

            <div className="bw-form-field">
              <label htmlFor="jrn-dest" className="bw-form-label">
                Destination <span className="bw-required">*</span>
              </label>
              <input
                id="jrn-dest"
                type="text"
                className={`bw-form-input ${validationErrors.destination ? 'error' : ''}`}
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                placeholder="e.g. Central Community Library"
              />
              {validationErrors.destination && (
                <span className="bw-field-error">{validationErrors.destination}</span>
              )}
            </div>
          </div>

          {/* Mode & Distance */}
          <div className="bw-form-row">
            <div className="bw-form-field">
              <label htmlFor="jrn-mode" className="bw-form-label">
                Travel Mode <span className="bw-required">*</span>
              </label>
              <select
                id="jrn-mode"
                className="bw-form-select"
                value={mode}
                onChange={(e) => setMode(e.target.value as JourneyMode)}
              >
                <option value="walk">Walk</option>
                <option value="bike">Bike / Cycling</option>
                <option value="transit">Public Transit</option>
                <option value="carpool">Carpool</option>
                <option value="car">Car (Single Occupancy)</option>
                <option value="other">Other</option>
              </select>
            </div>

            <div className="bw-form-field">
              <label htmlFor="jrn-distance" className="bw-form-label">
                Distance in km (Optional)
              </label>
              <input
                id="jrn-distance"
                type="number"
                step="0.1"
                min="0.1"
                max="1000"
                className={`bw-form-input ${validationErrors.distance ? 'error' : ''}`}
                value={distanceKmStr}
                onChange={(e) => setDistanceKmStr(e.target.value)}
                placeholder="e.g. 3.5"
              />
              {validationErrors.distance && (
                <span className="bw-field-error">{validationErrors.distance}</span>
              )}
            </div>
          </div>

          {/* Car Hint in Form */}
          {mode === 'car' && (
            <div className="bw-journey-car-hint" role="note">
              <span>🌱</span>
              <span>
                Lower-emission options: consider walking, cycling, transit or carpooling when feasible.
              </span>
            </div>
          )}

          {/* Notes */}
          <div className="bw-form-field">
            <label htmlFor="jrn-notes" className="bw-form-label">
              Trip Notes (Optional)
            </label>
            <textarea
              id="jrn-notes"
              rows={2}
              className="bw-form-textarea"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g. Quiet streets corridor, park trail, or route details..."
            />
          </div>

          {/* Visibility */}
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
                Whole Household (All members can view trip details)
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

          {/* Member picker if selected */}
          {visibility === 'selected' && (
            <div className="bw-form-field">
              <span className="bw-form-label">Select Members with Access</span>
              <div className="bw-member-picker-grid">
                {memberOptions.filter((m) => m.id !== currentUserId).map((m) => (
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

          {/* Form Footer */}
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
              variant="primary"
              disabled={!isValid || isSaving || staleVersionConflict}
            >
              {isSaving ? 'Saving…' : isEdit ? 'Save changes' : 'Log trip'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
