import { useState, useMemo } from 'react'
import {
  type HomeAirAction,
  type HomeAirActionStatus,
  type CreateHomeAirActionInput,
  type UpdateHomeAirActionInput,
} from '../../api/homeAir'
import { FIXTURE_MEMBERS } from '../../api/planner'
import { type MemberDirectoryEntry } from '../../api/households'
import { Button } from '../../components/Button'

interface ActionFormModalProps {
  isOpen: boolean
  onClose: () => void
  onSave: (input: CreateHomeAirActionInput | UpdateHomeAirActionInput, isEdit: boolean) => Promise<void>
  initialAction?: HomeAirAction | null
  householdId: string
  currentUserId: string
  members?: MemberDirectoryEntry[]
  isFixture?: boolean
  isSaving: boolean
  error: string | null
  staleVersionConflict: boolean
  onReloadLatest?: () => Promise<void>
}

export function ActionFormModal({
  isOpen,
  onClose,
  onSave,
  initialAction,
  householdId,
  currentUserId,
  members = [],
  isFixture = false,
  isSaving,
  error,
  staleVersionConflict,
  onReloadLatest,
}: ActionFormModalProps) {
  const memberOptions =
    members.length > 0
      ? members.map((m) => ({ id: m.user_id, displayName: m.display_name }))
      : isFixture
        ? FIXTURE_MEMBERS.map((m) => ({ id: m.id, displayName: m.displayName }))
        : [{ id: currentUserId, displayName: 'You' }]
  const isEdit = Boolean(initialAction)

  // Form state
  const [title, setTitle] = useState(() => initialAction?.title || '')
  const [status, setStatus] = useState<HomeAirActionStatus>(() => initialAction?.status || 'todo')
  const [room, setRoom] = useState(() => initialAction?.room || '')
  const [ownerId, setOwnerId] = useState<string>(() => initialAction?.ownerId || currentUserId)
  const [notes, setNotes] = useState(() => initialAction?.notes || '')

  // Comparison snapshot when reloaded after concurrency conflict
  const [serverVersionSnapshot, setServerVersionSnapshot] = useState<HomeAirAction | null>(null)

  // Validation
  const validationErrors = useMemo(() => {
    const errors: Record<string, string> = {}
    if (!title.trim()) {
      errors.title = 'Action title is required'
    }
    return errors
  }, [title])

  const isValid = Object.keys(validationErrors).length === 0

  if (!isOpen) return null

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isValid || isSaving) return

    if (isEdit) {
      const updatePayload: UpdateHomeAirActionInput = {
        title: title.trim(),
        status,
        room: room.trim() || null,
        ownerId: ownerId || null,
        notes: notes.trim() || null,
      }
      await onSave(updatePayload, true)
    } else {
      const createPayload: CreateHomeAirActionInput = {
        householdId,
        title: title.trim(),
        status,
        room: room.trim() || null,
        ownerId: ownerId || null,
        notes: notes.trim() || null,
      }
      await onSave(createPayload, false)
    }
  }

  const handleReload = async () => {
    if (onReloadLatest && initialAction) {
      setServerVersionSnapshot(initialAction)
      await onReloadLatest()
    }
  }

  return (
    <div
      className="bw-details-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="action-form-title"
    >
      <div className="bw-details-panel bw-journey-form-panel">
        {/* Header */}
        <div className="bw-details-header">
          <div>
            <span className="bw-details-label">
              {isEdit ? 'Edit Household Action' : 'New Indoor Air Action'}
            </span>
            <h2 id="action-form-title" className="bw-details-title">
              {isEdit ? 'Edit Action' : 'Add Action'}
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
            <div className="bw-stale-alert-title">⚠ Concurrency Conflict</div>
            <p className="bw-stale-alert-desc">
              Someone else updated this action while you were editing it. Your edits are preserved below so you can compare and decide what to keep.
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
              <div><strong>Status:</strong> {serverVersionSnapshot.status}</div>
              {serverVersionSnapshot.room && <div><strong>Room:</strong> {serverVersionSnapshot.room}</div>}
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
          {/* Action Title */}
          <div className="bw-form-field">
            <label htmlFor="action-title" className="bw-form-label">
              Action Title <span className="bw-required">*</span>
            </label>
            <input
              id="action-title"
              type="text"
              className={`bw-form-input ${validationErrors.title ? 'bw-input-invalid' : ''}`}
              placeholder="e.g. Open kitchen windows during high-heat cooking"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              disabled={isSaving}
              autoFocus
            />
            {validationErrors.title && (
              <span className="bw-field-error" role="alert">
                {validationErrors.title}
              </span>
            )}
          </div>

          {/* Status & Room in two columns */}
          <div className="bw-form-row">
            <div className="bw-form-field" style={{ flex: 1 }}>
              <label htmlFor="action-status" className="bw-form-label">
                Status
              </label>
              <select
                id="action-status"
                className="bw-form-select"
                value={status}
                onChange={(e) => setStatus(e.target.value as HomeAirActionStatus)}
                disabled={isSaving}
              >
                <option value="todo">To Do</option>
                <option value="doing">Doing</option>
                <option value="done">Done</option>
              </select>
            </div>

            <div className="bw-form-field" style={{ flex: 1 }}>
              <label htmlFor="action-room" className="bw-form-label">
                Room or Location <span className="bw-optional">(optional)</span>
              </label>
              <input
                id="action-room"
                type="text"
                className="bw-form-input"
                placeholder="e.g. Kitchen, Bedrooms, Entire Flat"
                value={room}
                onChange={(e) => setRoom(e.target.value)}
                disabled={isSaving}
              />
            </div>
          </div>

          {/* Assigned Household Member */}
          <div className="bw-form-field">
            <label htmlFor="action-owner" className="bw-form-label">
              Assigned Member <span className="bw-optional">(optional)</span>
            </label>
            <select
              id="action-owner"
              className="bw-form-select"
              value={ownerId}
              onChange={(e) => setOwnerId(e.target.value)}
              disabled={isSaving}
            >
              <option value="">Unassigned</option>
              {memberOptions.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.displayName} {m.id === currentUserId ? '(You)' : ''}
                </option>
              ))}
            </select>
          </div>

          {/* Notes */}
          <div className="bw-form-field">
            <label htmlFor="action-notes" className="bw-form-label">
              Notes or Reminders <span className="bw-optional">(optional)</span>
            </label>
            <textarea
              id="action-notes"
              className="bw-form-textarea"
              placeholder="e.g. Turn on fan 5 minutes before cooking and leave on for 15 minutes after."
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
              {isSaving ? 'Saving...' : isEdit ? 'Save changes' : 'Add action'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
