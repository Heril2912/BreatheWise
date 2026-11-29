import { useState, useEffect, useCallback, useRef, type FormEvent } from 'react'
import {
  getChildProfiles,
  createChildProfile,
  getChildDetail,
  updateChildProfile,
  archiveChildProfile,
  proposeGuardian,
  getMyPendingGuardianInvitations,
  respondToGuardianInvitation,
  relinquishGuardianship,
  type ChildProfileSummary,
  type ChildProfileDetailResponse,
  type GuardianInvitationReviewResponse,
  type MemberDirectoryEntry,
} from '../../api/households'
import { ApiError } from '../../api/client'
import { getInitials } from '../../shared/formatters'
import '../household/AdminDashboardPage.css'

interface ManagedProfilesSectionProps {
  householdId: string
  householdName: string
  members: MemberDirectoryEntry[]
  isFixture?: boolean
}

export function ManagedProfilesSection({
  householdId,
  householdName,
  members,
  isFixture = false,
}: ManagedProfilesSectionProps) {
  const [children, setChildren] = useState<ChildProfileSummary[]>([])
  const [pendingInvitations, setPendingInvitations] = useState<
    GuardianInvitationReviewResponse[]
  >([])
  const [isLoading, setIsLoading] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  // Creation modal
  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [createName, setCreateName] = useState('')
  const [createAgeGroup, setCreateAgeGroup] = useState<string>('')
  const [confirmManagement, setConfirmManagement] = useState(false)
  const [createError, setCreateError] = useState<string | null>(null)
  const [isCreating, setIsCreating] = useState(false)

  // Detail / Manage modal
  const [selectedChildDetail, setSelectedChildDetail] =
    useState<ChildProfileDetailResponse | null>(null)
  const [detailModalOpen, setDetailModalOpen] = useState(false)
  const [editName, setEditName] = useState('')
  const [editAgeGroup, setEditAgeGroup] = useState<string>('')
  const [editError, setEditError] = useState<string | null>(null)
  const [isEditing, setIsEditing] = useState(false)

  // Propose guardian
  const [proposeAdultId, setProposeAdultId] = useState('')
  const [proposePassword, setProposePassword] = useState('')
  const [proposeError, setProposeError] = useState<string | null>(null)
  const [proposeSuccess, setProposeSuccess] = useState<string | null>(null)
  const [isProposing, setIsProposing] = useState(false)

  // Archive profile
  const [archivePassword, setArchivePassword] = useState('')
  const [archiveError, setArchiveError] = useState<string | null>(null)
  const [isArchiving, setIsArchiving] = useState(false)
  const [showArchiveConfirm, setShowArchiveConfirm] = useState(false)

  // Relinquish guardianship
  const [relinquishPassword, setRelinquishPassword] = useState('')
  const [relinquishError, setRelinquishError] = useState<string | null>(null)
  const [isRelinquishing, setIsRelinquishing] = useState(false)
  const [showRelinquishConfirm, setShowRelinquishConfirm] = useState(false)

  // Response to pending invitations
  const [respondingInvId, setRespondingInvId] = useState<string | null>(null)

  // Request race isolation guards
  const profileReqGen = useRef(0)
  const abortControllerRef = useRef<AbortController | null>(null)

  const loadData = useCallback(async () => {
    if (isFixture) return
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    const controller = new AbortController()
    abortControllerRef.current = controller
    const currentGen = ++profileReqGen.current

    setIsLoading(true)
    setErrorMessage(null)
    try {
      const [childRes, invRes] = await Promise.all([
        getChildProfiles(householdId, controller.signal),
        getMyPendingGuardianInvitations(householdId, controller.signal),
      ])
      if (currentGen === profileReqGen.current) {
        setChildren(childRes.children)
        setPendingInvitations(invRes.invitations)
      }
    } catch (err: unknown) {
      if (err instanceof ApiError && err.isAborted) return
      if (currentGen === profileReqGen.current) {
        setErrorMessage(
          err instanceof Error ? err.message : 'Unable to load managed profiles.'
        )
      }
    } finally {
      if (currentGen === profileReqGen.current) {
        setIsLoading(false)
      }
    }
  }, [householdId, isFixture])

  useEffect(() => {
    let ignore = false
    if (!isFixture) {
      const controller = new AbortController()
      abortControllerRef.current = controller
      const currentGen = ++profileReqGen.current

      Promise.all([
        getChildProfiles(householdId, controller.signal),
        getMyPendingGuardianInvitations(householdId, controller.signal),
      ])
        .then(([childRes, invRes]) => {
          if (!ignore && currentGen === profileReqGen.current) {
            setChildren(childRes.children)
            setPendingInvitations(invRes.invitations)
          }
        })
        .catch((err: unknown) => {
          if (err instanceof ApiError && err.isAborted) return
          if (!ignore && currentGen === profileReqGen.current) {
            setErrorMessage(
              err instanceof Error ? err.message : 'Unable to load managed profiles.'
            )
          }
        })
    }
    return () => {
      ignore = true
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
      }
    }
  }, [householdId, isFixture])

  const modalTriggerRef = useRef<HTMLElement | null>(null)
  useEffect(() => {
    if (!createModalOpen && !detailModalOpen) return
    modalTriggerRef.current = document.activeElement as HTMLElement | null
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (createModalOpen && !isCreating) {
        setCreateModalOpen(false)
      } else if (
        detailModalOpen &&
        !isEditing &&
        !isProposing &&
        !isArchiving &&
        !isRelinquishing
      ) {
        setDetailModalOpen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      modalTriggerRef.current?.focus?.()
    }
  }, [
    createModalOpen,
    isCreating,
    detailModalOpen,
    isEditing,
    isProposing,
    isArchiving,
    isRelinquishing,
  ])

  const handleOpenDetail = async (childId: string) => {
    setEditError(null)
    setProposeError(null)
    setProposeSuccess(null)
    setArchiveError(null)
    setRelinquishError(null)
    setShowArchiveConfirm(false)
    setShowRelinquishConfirm(false)
    setProposeAdultId('')
    setProposePassword('')
    setArchivePassword('')
    setRelinquishPassword('')

    try {
      const detail = await getChildDetail(householdId, childId)
      setSelectedChildDetail(detail)
      setEditName(detail.child.display_name)
      setEditAgeGroup(detail.child.age_group || '')
      setDetailModalOpen(true)
    } catch (err: unknown) {
      setErrorMessage(
        err instanceof Error ? err.message : 'Unable to view child profile.'
      )
    }
  }

  const handleCreateSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!createName.trim()) {
      setCreateError('Please enter a display name.')
      return
    }
    if (!confirmManagement) {
      setCreateError('You must explicitly confirm that you will manage this child profile.')
      return
    }

    setIsCreating(true)
    setCreateError(null)
    try {
      await createChildProfile(householdId, {
        display_name: createName.trim(),
        age_group: (createAgeGroup as 'infant' | 'toddler' | 'child' | 'teen') || null,
        confirm_management: true,
      })
      setCreateModalOpen(false)
      setCreateName('')
      setCreateAgeGroup('')
      setConfirmManagement(false)
      await loadData()
    } catch (err: unknown) {
      setCreateError(
        err instanceof Error ? err.message : 'Unable to create managed profile.'
      )
    } finally {
      setIsCreating(false)
    }
  }

  const handleEditSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!selectedChildDetail) return
    if (!editName.trim()) {
      setEditError('Display name cannot be empty.')
      return
    }

    setIsEditing(true)
    setEditError(null)
    try {
      const updated = await updateChildProfile(
        householdId,
        selectedChildDetail.child.id,
        {
          display_name: editName.trim(),
          age_group: (editAgeGroup as 'infant' | 'toddler' | 'child' | 'teen') || null,
          version: selectedChildDetail.child.version,
        }
      )
      setSelectedChildDetail({
        ...selectedChildDetail,
        child: updated,
      })
      await loadData()
    } catch (err: unknown) {
      setEditError(
        err instanceof Error ? err.message : 'Unable to update profile.'
      )
    } finally {
      setIsEditing(false)
    }
  }

  const handleProposeGuardian = async (e: FormEvent) => {
    e.preventDefault()
    if (!selectedChildDetail) return
    if (!proposeAdultId) {
      setProposeError('Please select an active adult member.')
      return
    }
    if (!proposePassword) {
      setProposeError('Please enter your current password.')
      return
    }

    setIsProposing(true)
    setProposeError(null)
    setProposeSuccess(null)
    try {
      await proposeGuardian(householdId, selectedChildDetail.child.id, {
        proposed_adult_user_id: proposeAdultId,
        current_password: proposePassword,
      })
      setProposeSuccess('Guardian invitation sent successfully.')
      setProposeAdultId('')
      setProposePassword('')
    } catch (err: unknown) {
      setProposeError(
        err instanceof Error ? err.message : 'Unable to propose guardian.'
      )
    } finally {
      setIsProposing(false)
    }
  }

  const handleArchiveProfile = async () => {
    if (!selectedChildDetail) return
    if (!archivePassword) {
      setArchiveError('Please enter your current password.')
      return
    }

    setIsArchiving(true)
    setArchiveError(null)
    try {
      await archiveChildProfile(householdId, selectedChildDetail.child.id, {
        current_password: archivePassword,
        version: selectedChildDetail.child.version,
      })
      setDetailModalOpen(false)
      setSelectedChildDetail(null)
      await loadData()
    } catch (err: unknown) {
      setArchiveError(
        err instanceof Error ? err.message : 'Unable to archive child profile.'
      )
    } finally {
      setIsArchiving(false)
    }
  }

  const handleRelinquish = async () => {
    if (!selectedChildDetail) return
    if (!relinquishPassword) {
      setRelinquishError('Please enter your current password.')
      return
    }

    setIsRelinquishing(true)
    setRelinquishError(null)
    try {
      await relinquishGuardianship(
        householdId,
        selectedChildDetail.child.id,
        relinquishPassword
      )
      setDetailModalOpen(false)
      setSelectedChildDetail(null)
      await loadData()
    } catch (err: unknown) {
      setRelinquishError(
        err instanceof Error ? err.message : 'Unable to relinquish guardianship.'
      )
    } finally {
      setIsRelinquishing(false)
    }
  }

  const handleRespondInvitation = async (invId: string, accept: boolean) => {
    setRespondingInvId(invId)
    try {
      await respondToGuardianInvitation(householdId, invId, accept)
      await loadData()
    } catch (err: unknown) {
      setErrorMessage(
        err instanceof Error ? err.message : 'Unable to respond to invitation.'
      )
    } finally {
      setRespondingInvId(null)
    }
  }

  return (
    <section className="dashboard-card" aria-labelledby="managed-profiles-heading">
      <div className="card-header-row">
        <div>
          <h2 id="managed-profiles-heading" className="card-heading">
            Managed child profiles ({children.length})
          </h2>
          <p
            style={{
              margin: '0.25rem 0 0 0',
              fontSize: '0.8125rem',
              color: 'var(--bw-color-text-muted, #B4B8B2)',
            }}
          >
            Children receive no login accounts. Guardianship is an explicit application
            relationship held by active adult members.
          </p>
        </div>
        <button
          type="button"
          className="card-action-btn"
          onClick={() => {
            setCreateError(null)
            setCreateName('')
            setCreateAgeGroup('')
            setConfirmManagement(false)
            setCreateModalOpen(true)
          }}
        >
          Add child profile
        </button>
      </div>

      {errorMessage && (
        <div className="status-banner status-banner-error" style={{ marginBottom: '1rem' }}>
          <span>{errorMessage}</span>
        </div>
      )}

      {/* Pending Guardian Invitations for Current User */}
      {pendingInvitations.length > 0 && (
        <div
          style={{
            backgroundColor: '#eff6ff',
            border: '1px solid #bfdbfe',
            borderRadius: '6px',
            padding: '1rem',
            marginBottom: '1rem',
          }}
        >
          <h3
            style={{
              margin: '0 0 0.5rem 0',
              fontSize: '0.9375rem',
              color: '#1e3a8a',
            }}
          >
            Guardian invitations pending your response ({pendingInvitations.length})
          </h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            {pendingInvitations.map((inv) => (
              <div
                key={inv.invitation_id}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  backgroundColor: '#fff',
                  padding: '0.625rem 0.875rem',
                  borderRadius: '6px',
                  border: '1px solid #dbeafe',
                }}
              >
                <div>
                  <div style={{ fontSize: '0.875rem', fontWeight: 600, color: 'var(--bw-color-text, #F2F4F1)' }}>
                    {inv.child_display_name}
                  </div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                    Proposed by: {inv.proposing_guardian_name} · Expires:{' '}
                    {new Date(inv.expires_at).toLocaleDateString()}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem' }}>
                  <button
                    type="button"
                    className="card-action-btn"
                    style={{ fontSize: '0.75rem', padding: '0.25rem 0.6rem' }}
                    disabled={respondingInvId === inv.invitation_id}
                    onClick={() => handleRespondInvitation(inv.invitation_id, true)}
                  >
                    Accept
                  </button>
                  <button
                    type="button"
                    className="inline-action-btn"
                    style={{ fontSize: '0.75rem', color: '#b91c1c' }}
                    disabled={respondingInvId === inv.invitation_id}
                    onClick={() => handleRespondInvitation(inv.invitation_id, false)}
                  >
                    Decline
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Authorized Child Profiles List */}
      {isLoading ? (
        <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
          Loading managed profiles...
        </p>
      ) : children.length > 0 ? (
        <div className="members-list" role="list">
          {children.map((child) => (
            <div key={child.id} className="member-row" role="listitem">
              <div className="member-info-cell">
                <div className="member-avatar" aria-hidden="true">
                  {getInitials(child.display_name)}
                </div>
                <div>
                  <span className="member-name">{child.display_name}</span>
                  {child.age_group && (
                    <span
                      style={{
                        marginLeft: '0.5rem',
                        fontSize: '0.6875rem',
                        textTransform: 'capitalize',
                        backgroundColor: 'var(--bw-color-raised, #2C2F34)',
                        padding: '0.125rem 0.375rem',
                        borderRadius: '4px',
                        color: 'var(--bw-color-text-muted, #B4B8B2)',
                      }}
                    >
                      {child.age_group}
                    </span>
                  )}
                </div>
              </div>
              <div>
                <button
                  type="button"
                  className="inline-action-btn"
                  style={{ fontSize: '0.8125rem', padding: '0.25rem 0.5rem' }}
                  onClick={() => handleOpenDetail(child.id)}
                >
                  Manage Profile & Guardians
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p
          style={{
            margin: 0,
            fontSize: '0.875rem',
            color: 'var(--bw-color-text-muted, #B4B8B2)',
            lineHeight: 1.5,
          }}
        >
          You do not currently manage any child profiles in {householdName}.
        </p>
      )}

      {/* Create Child Profile Modal */}
      {createModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-child-title"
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
            if (e.target === e.currentTarget && !isCreating) setCreateModalOpen(false)
          }}
        >
          <div
            style={{
              backgroundColor: 'var(--bw-color-surface, #24262A)',
              borderRadius: '8px',
              maxWidth: '460px',
              width: '100%',
              padding: '1.5rem',
              boxShadow: '0 10px 25px rgba(0, 0, 0, 0.1)',
            }}
          >
            <h2 id="create-child-title" style={{ margin: '0 0 0.5rem 0', fontSize: '1.25rem', color: 'var(--bw-color-text, #F2F4F1)' }}>
              Add a child profile
            </h2>
            <p style={{ margin: '0 0 1rem 0', fontSize: '0.875rem', color: 'var(--bw-color-text-muted, #B4B8B2)', lineHeight: 1.45 }}>
              Child profiles have no passwords or login credentials. As the creator, you become an initial guardian with care coordination access.
            </p>

            <form onSubmit={handleCreateSubmit}>
              <div className="input-group" style={{ marginBottom: '1rem' }}>
                <label htmlFor="child-display-name" className="input-label">
                  Child display name *
                </label>
                <input
                  id="child-display-name"
                  type="text"
                  className="text-input"
                  value={createName}
                  onChange={(e) => setCreateName(e.target.value)}
                  placeholder="e.g. Aarav"
                  disabled={isCreating}
                  required
                />
              </div>

              <div className="input-group" style={{ marginBottom: '1rem' }}>
                <label htmlFor="child-age-group" className="input-label">
                  Age group (optional)
                </label>
                <select
                  id="child-age-group"
                  className="text-input"
                  value={createAgeGroup}
                  onChange={(e) => setCreateAgeGroup(e.target.value)}
                  disabled={isCreating}
                >
                  <option value="">Prefer not to say</option>
                  <option value="infant">Infant (0-1 yr)</option>
                  <option value="toddler">Toddler (1-3 yrs)</option>
                  <option value="child">Child (4-12 yrs)</option>
                  <option value="teen">Teen (13-17 yrs)</option>
                </select>
              </div>

              <div
                style={{
                  backgroundColor: 'var(--bw-color-raised, #2C2F34)',
                  padding: '0.75rem',
                  borderRadius: '6px',
                  marginBottom: '1rem',
                  fontSize: '0.8125rem',
                }}
              >
                <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={confirmManagement}
                    onChange={(e) => setConfirmManagement(e.target.checked)}
                    disabled={isCreating}
                    style={{ marginTop: '0.2rem' }}
                  />
                  <span>
                    I confirm that I am creating this managed profile for coordination within {householdName} and will manage its schedule and privacy preferences.
                  </span>
                </label>
              </div>

              {createError && (
                <div className="status-banner status-banner-error" style={{ marginBottom: '1rem' }}>
                  <span>{createError}</span>
                </div>
              )}

              <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
                <button
                  type="button"
                  className="inline-action-btn"
                  onClick={() => setCreateModalOpen(false)}
                  disabled={isCreating}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="submit-btn"
                  style={{ width: 'auto', padding: '0.5rem 1.25rem' }}
                  disabled={isCreating}
                >
                  {isCreating ? 'Creating...' : 'Create profile'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Manage Child Profile & Guardians Modal */}
      {detailModalOpen && selectedChildDetail && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="detail-child-title"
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
            if (e.target === e.currentTarget && !isEditing && !isProposing && !isArchiving && !isRelinquishing) {
              setDetailModalOpen(false)
            }
          }}
        >
          <div
            style={{
              backgroundColor: 'var(--bw-color-surface, #24262A)',
              borderRadius: '8px',
              maxWidth: '520px',
              width: '100%',
              maxHeight: '90vh',
              overflowY: 'auto',
              padding: '1.5rem',
              boxShadow: '0 10px 25px rgba(0, 0, 0, 0.1)',
            }}
          >
            <h2 id="detail-child-title" style={{ margin: '0 0 0.5rem 0', fontSize: '1.25rem', color: 'var(--bw-color-text, #F2F4F1)' }}>
              Manage {selectedChildDetail.child.display_name}
            </h2>

            {/* Profile details edit form */}
            <form onSubmit={handleEditSubmit} style={{ marginBottom: '1.5rem' }}>
              <h3 style={{ fontSize: '0.9375rem', margin: '0 0 0.75rem 0', color: 'var(--bw-color-text, #F2F4F1)' }}>
                Profile details
              </h3>
              <div className="input-group" style={{ marginBottom: '0.75rem' }}>
                <label htmlFor="edit-child-name" className="input-label">
                  Display name
                </label>
                <input
                  id="edit-child-name"
                  type="text"
                  className="text-input"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  disabled={isEditing}
                  required
                />
              </div>

              <div className="input-group" style={{ marginBottom: '0.75rem' }}>
                <label htmlFor="edit-child-age" className="input-label">
                  Age group
                </label>
                <select
                  id="edit-child-age"
                  className="text-input"
                  value={editAgeGroup}
                  onChange={(e) => setEditAgeGroup(e.target.value)}
                  disabled={isEditing}
                >
                  <option value="">Prefer not to say</option>
                  <option value="infant">Infant (0-1 yr)</option>
                  <option value="toddler">Toddler (1-3 yrs)</option>
                  <option value="child">Child (4-12 yrs)</option>
                  <option value="teen">Teen (13-17 yrs)</option>
                </select>
              </div>

              {editError && (
                <div className="status-banner status-banner-error" style={{ marginBottom: '0.75rem' }}>
                  <span>{editError}</span>
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                <button
                  type="submit"
                  className="card-action-btn"
                  disabled={isEditing}
                >
                  {isEditing ? 'Saving...' : 'Save changes'}
                </button>
              </div>
            </form>

            <hr style={{ border: 'none', borderTop: '1px solid var(--bw-color-border, #3A3D43)', margin: '1.25rem 0' }} />

            {/* Active Guardians List */}
            <div style={{ marginBottom: '1.5rem' }}>
              <h3 style={{ fontSize: '0.9375rem', margin: '0 0 0.5rem 0', color: 'var(--bw-color-text, #F2F4F1)' }}>
                Active guardians ({selectedChildDetail.guardians.length})
              </h3>
              <div className="members-list" role="list">
                {selectedChildDetail.guardians.map((g) => (
                  <div key={g.guardian_id} className="member-row" role="listitem">
                    <span style={{ fontSize: '0.875rem', fontWeight: 500 }}>
                      {g.display_name} {g.is_current_user && '(You)'}
                    </span>
                    <span className="member-role-badge">Guardian</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Propose Co-Guardian */}
            <form onSubmit={handleProposeGuardian} style={{ marginBottom: '1.5rem' }}>
              <h3 style={{ fontSize: '0.9375rem', margin: '0 0 0.5rem 0', color: 'var(--bw-color-text, #F2F4F1)' }}>
                Invite co-guardian
              </h3>
              <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.8125rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                Propose another active adult member in {householdName} to share care coordination. Requires your password.
              </p>

              <div className="input-group" style={{ marginBottom: '0.75rem' }}>
                <label htmlFor="propose-adult-select" className="input-label">
                  Select household adult
                </label>
                <select
                  id="propose-adult-select"
                  className="text-input"
                  value={proposeAdultId}
                  onChange={(e) => setProposeAdultId(e.target.value)}
                  disabled={isProposing}
                >
                  <option value="">Select an adult member...</option>
                  {members
                    .filter((m) => !m.is_current_user && !selectedChildDetail.guardians.some((g) => g.user_id === m.user_id))
                    .map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.display_name} ({m.role})
                      </option>
                    ))}
                </select>
              </div>

              <div className="input-group" style={{ marginBottom: '0.75rem' }}>
                <label htmlFor="propose-password" className="input-label">
                  Your current password
                </label>
                <input
                  id="propose-password"
                  type="password"
                  className="text-input"
                  value={proposePassword}
                  onChange={(e) => setProposePassword(e.target.value)}
                  placeholder="Confirm password to propose guardian"
                  disabled={isProposing}
                />
              </div>

              {proposeError && (
                <div className="status-banner status-banner-error" style={{ marginBottom: '0.75rem' }}>
                  <span>{proposeError}</span>
                </div>
              )}
              {proposeSuccess && (
                <div className="status-banner status-banner-success" style={{ marginBottom: '0.75rem' }}>
                  <span>{proposeSuccess}</span>
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                <button
                  type="submit"
                  className="card-action-btn"
                  disabled={isProposing || !proposeAdultId || !proposePassword}
                >
                  {isProposing ? 'Sending...' : 'Send proposal'}
                </button>
              </div>
            </form>

            <hr style={{ border: 'none', borderTop: '1px solid var(--bw-color-border, #3A3D43)', margin: '1.25rem 0' }} />

            {/* Relinquish Guardianship Section */}
            <div style={{ marginBottom: '1.25rem' }}>
              <h3 style={{ fontSize: '0.9375rem', margin: '0 0 0.5rem 0', color: 'var(--bw-color-text, #F2F4F1)' }}>
                Relinquish guardianship
              </h3>
              <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.8125rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                Step down as a guardian for {selectedChildDetail.child.display_name}. Another guardian must remain.
              </p>

              {!showRelinquishConfirm ? (
                <button
                  type="button"
                  className="inline-action-btn"
                  style={{ color: '#b91c1c' }}
                  onClick={() => setShowRelinquishConfirm(true)}
                >
                  Relinquish my guardianship...
                </button>
              ) : (
                <div style={{ backgroundColor: '#fff1f2', padding: '0.75rem', borderRadius: '6px' }}>
                  <div className="input-group" style={{ marginBottom: '0.75rem' }}>
                    <label htmlFor="relinquish-pw" className="input-label" style={{ color: '#9f1239' }}>
                      Confirm your password to relinquish
                    </label>
                    <input
                      id="relinquish-pw"
                      type="password"
                      className="text-input"
                      value={relinquishPassword}
                      onChange={(e) => setRelinquishPassword(e.target.value)}
                      disabled={isRelinquishing}
                    />
                  </div>
                  {relinquishError && (
                    <div className="status-banner status-banner-error" style={{ marginBottom: '0.75rem' }}>
                      <span>{relinquishError}</span>
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: '0.5rem', justifyContent: 'flex-end' }}>
                    <button
                      type="button"
                      className="inline-action-btn"
                      onClick={() => {
                        setShowRelinquishConfirm(false)
                        setRelinquishPassword('')
                        setRelinquishError(null)
                      }}
                      disabled={isRelinquishing}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="submit-btn"
                      style={{ width: 'auto', backgroundColor: '#be123c', borderColor: '#be123c', padding: '0.35rem 0.75rem' }}
                      onClick={handleRelinquish}
                      disabled={isRelinquishing || !relinquishPassword}
                    >
                      {isRelinquishing ? 'Processing...' : 'Confirm Relinquish'}
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Archive Child Profile Section */}
            <div style={{ marginBottom: '1rem' }}>
              <h3 style={{ fontSize: '0.9375rem', margin: '0 0 0.5rem 0', color: 'var(--bw-color-text, #F2F4F1)' }}>
                Archive profile
              </h3>
              <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.8125rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                Archiving removes the child profile from household views. Preserves care history for existing guardians.
              </p>

              {!showArchiveConfirm ? (
                <button
                  type="button"
                  className="inline-action-btn"
                  style={{ color: '#b91c1c' }}
                  onClick={() => setShowArchiveConfirm(true)}
                >
                  Archive child profile...
                </button>
              ) : (
                <div style={{ backgroundColor: '#fff1f2', padding: '0.75rem', borderRadius: '6px' }}>
                  <div className="input-group" style={{ marginBottom: '0.75rem' }}>
                    <label htmlFor="archive-pw" className="input-label" style={{ color: '#9f1239' }}>
                      Confirm your password to archive
                    </label>
                    <input
                      id="archive-pw"
                      type="password"
                      className="text-input"
                      value={archivePassword}
                      onChange={(e) => setArchivePassword(e.target.value)}
                      disabled={isArchiving}
                    />
                  </div>
                  {archiveError && (
                    <div className="status-banner status-banner-error" style={{ marginBottom: '0.75rem' }}>
                      <span>{archiveError}</span>
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: '0.5rem', justifyContent: 'flex-end' }}>
                    <button
                      type="button"
                      className="inline-action-btn"
                      onClick={() => {
                        setShowArchiveConfirm(false)
                        setArchivePassword('')
                        setArchiveError(null)
                      }}
                      disabled={isArchiving}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="submit-btn"
                      style={{ width: 'auto', backgroundColor: '#be123c', borderColor: '#be123c', padding: '0.35rem 0.75rem' }}
                      onClick={handleArchiveProfile}
                      disabled={isArchiving || !archivePassword}
                    >
                      {isArchiving ? 'Archiving...' : 'Confirm Archive'}
                    </button>
                  </div>
                </div>
              )}
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '1.5rem' }}>
              <button
                type="button"
                className="submit-btn"
                style={{ width: 'auto', padding: '0.5rem 1.25rem' }}
                onClick={() => setDetailModalOpen(false)}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
