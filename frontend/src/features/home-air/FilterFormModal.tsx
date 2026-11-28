import { useState, useMemo } from 'react'
import {
  type HomeAirFilter,
  type CreateHomeAirFilterInput,
  type UpdateHomeAirFilterInput,
  formatLocalYmd,
  computeNextDueDate,
} from '../../api/homeAir'
import { Button } from '../../components/Button'

interface FilterFormModalProps {
  isOpen: boolean
  onClose: () => void
  onSave: (input: CreateHomeAirFilterInput | UpdateHomeAirFilterInput, isEdit: boolean) => Promise<void>
  initialFilter?: HomeAirFilter | null
  householdId: string
  isSaving: boolean
  error: string | null
  staleVersionConflict: boolean
  onReloadLatest?: () => Promise<void>
}

export function FilterFormModal({
  isOpen,
  onClose,
  onSave,
  initialFilter,
  householdId,
  isSaving,
  error,
  staleVersionConflict,
  onReloadLatest,
}: FilterFormModalProps) {
  const isEdit = Boolean(initialFilter)

  // Default installed date to today in local YYYY-MM-DD
  const [todayYmd] = useState(() => formatLocalYmd(new Date()))

  // Form state
  const [location, setLocation] = useState(() => initialFilter?.location || '')
  const [installedDate, setInstalledDate] = useState(() => initialFilter?.installedDate || todayYmd)
  const [intervalDaysStr, setIntervalDaysStr] = useState<string>(() => {
    return initialFilter?.intervalDays ? String(initialFilter.intervalDays) : '90'
  })
  const [notes, setNotes] = useState(() => initialFilter?.notes || '')

  // Comparison snapshot when reloaded after concurrency conflict
  const [serverVersionSnapshot, setServerVersionSnapshot] = useState<HomeAirFilter | null>(null)

  // Validation
  const validationErrors = useMemo(() => {
    const errors: Record<string, string> = {}

    if (!location.trim()) {
      errors.location = 'Filter location is required (e.g. Living Room Purifier)'
    }

    if (!installedDate) {
      errors.installedDate = 'Date installed is required'
    } else if (installedDate > todayYmd) {
      errors.installedDate = 'Installed date cannot be in the future'
    }

    const intervalVal = Number(intervalDaysStr)
    if (!intervalDaysStr.trim() || isNaN(intervalVal) || !Number.isInteger(intervalVal) || intervalVal < 1 || intervalVal > 730) {
      errors.intervalDays = 'Replacement interval must be a whole number of days between 1 and 730'
    }

    return errors
  }, [location, installedDate, intervalDaysStr, todayYmd])

  const isValid = Object.keys(validationErrors).length === 0

  // Preview next due date
  const previewDueDate = useMemo(() => {
    const intervalVal = Number(intervalDaysStr)
    if (installedDate && !isNaN(intervalVal) && Number.isInteger(intervalVal) && intervalVal >= 1 && intervalVal <= 730) {
      return computeNextDueDate(installedDate, intervalVal)
    }
    return null
  }, [installedDate, intervalDaysStr])

  if (!isOpen) return null

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValid || isSaving) return

    const intervalVal = Number(intervalDaysStr)

    if (isEdit) {
      const updatePayload: UpdateHomeAirFilterInput = {
        location: location.trim(),
        installedDate,
        intervalDays: intervalVal,
        notes: notes.trim() || null,
      }
      await onSave(updatePayload, true)
    } else {
      const createPayload: CreateHomeAirFilterInput = {
        householdId,
        location: location.trim(),
        installedDate,
        intervalDays: intervalVal,
        notes: notes.trim() || null,
      }
      await onSave(createPayload, false)
    }
  }

  const handleReload = async () => {
    if (onReloadLatest && initialFilter) {
      setServerVersionSnapshot(initialFilter)
      await onReloadLatest()
    }
  }

  return (
    <div
      className="bw-details-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="filter-form-title"
    >
      <div className="bw-details-panel bw-journey-form-panel">
        {/* Header */}
        <div className="bw-details-header">
          <div>
            <span className="bw-details-label">
              {isEdit ? 'Edit Filter Schedule' : 'Track Filter Replacement'}
            </span>
            <h2 id="filter-form-title" className="bw-details-title">
              {isEdit ? 'Edit Filter' : 'Add Filter'}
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

        {/* Notice of computed replacement */}
        <div className="bw-journey-modal-note">
          <span aria-hidden="true">ℹ</span>
          <span>
            Due dates are calculated strictly from the date you installed the filter and the manufacturer replacement interval on the label. No products are promoted.
          </span>
        </div>

        {/* Stale version conflict prompt */}
        {staleVersionConflict && (
          <div className="bw-stale-alert" role="alert">
            <div className="bw-stale-alert-title">⚠ Concurrency Conflict</div>
            <p className="bw-stale-alert-desc">
              Someone else updated this filter entry while you were editing it. Your edits are preserved below so you can compare and decide what to keep.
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
              <div><strong>Location:</strong> {serverVersionSnapshot.location}</div>
              <div><strong>Installed:</strong> {serverVersionSnapshot.installedDate}</div>
              <div><strong>Interval:</strong> Every {serverVersionSnapshot.intervalDays} days</div>
              {serverVersionSnapshot.notes && <div><strong>Notes:</strong> {serverVersionSnapshot.notes}</div>}
            </div>
            <p className="bw-server-snapshot-note">
              Review your unsaved edits in the form below, make any adjustments needed, and press &quot;Save changes&quot; to apply.
            </p>
          </div>
        )}

        {error && (
          <div className="bw-form-error-banner" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="bw-journey-form" noValidate>
          {/* Location / Device */}
          <div className="bw-form-field">
            <label htmlFor="filter-location" className="bw-form-label">
              Device or Location <span className="bw-required">*</span>
            </label>
            <input
              id="filter-location"
              type="text"
              className={`bw-form-input ${validationErrors.location ? 'bw-input-invalid' : ''}`}
              placeholder="e.g. Living Room Purifier, Central HVAC Return"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              disabled={isSaving}
              autoFocus
            />
            {validationErrors.location && (
              <span className="bw-field-error" role="alert">
                {validationErrors.location}
              </span>
            )}
          </div>

          {/* Installed Date & Interval */}
          <div className="bw-form-row">
            <div className="bw-form-field" style={{ flex: 1 }}>
              <label htmlFor="filter-installed-date" className="bw-form-label">
                Date Installed <span className="bw-required">*</span>
              </label>
              <input
                id="filter-installed-date"
                type="date"
                max={todayYmd}
                className={`bw-form-input ${validationErrors.installedDate ? 'bw-input-invalid' : ''}`}
                value={installedDate}
                onChange={(e) => setInstalledDate(e.target.value)}
                disabled={isSaving}
              />
              {validationErrors.installedDate && (
                <span className="bw-field-error" role="alert">
                  {validationErrors.installedDate}
                </span>
              )}
            </div>

            <div className="bw-form-field" style={{ flex: 1 }}>
              <label htmlFor="filter-interval" className="bw-form-label">
                Interval (days) <span className="bw-required">*</span>
              </label>
              <input
                id="filter-interval"
                type="number"
                min="1"
                max="730"
                step="1"
                className={`bw-form-input ${validationErrors.intervalDays ? 'bw-input-invalid' : ''}`}
                placeholder="e.g. 90"
                value={intervalDaysStr}
                onChange={(e) => setIntervalDaysStr(e.target.value)}
                disabled={isSaving}
              />
              {validationErrors.intervalDays && (
                <span className="bw-field-error" role="alert">
                  {validationErrors.intervalDays}
                </span>
              )}
            </div>
          </div>

          {/* Calculated Due Preview */}
          {previewDueDate && (
            <div className="bw-homeair-preview-due" role="note">
              <span>Next replacement due: <strong>{previewDueDate}</strong></span>
            </div>
          )}

          {/* Notes */}
          <div className="bw-form-field">
            <label htmlFor="filter-notes" className="bw-form-label">
              Filter Model or Size Details <span className="bw-optional">(optional)</span>
            </label>
            <textarea
              id="filter-notes"
              className="bw-form-textarea"
              placeholder="e.g. 20x25x1 MERV 11 pleated filter from hardware store or HEPA Type B cartridge"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              disabled={isSaving}
              rows={3}
            />
          </div>

          {/* Form Actions */}
          <div className="bw-form-actions">
            <Button
              variant="secondary"
              type="button"
              onClick={onClose}
              disabled={isSaving}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              type="submit"
              disabled={!isValid || isSaving}
            >
              {isSaving ? 'Saving...' : isEdit ? 'Save changes' : 'Add filter schedule'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
