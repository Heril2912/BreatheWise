import { useState, useEffect, useCallback, type FormEvent } from 'react'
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

  const loadData = useCallback(async () => {
    if (isFixture) return
    setIsLoading(true)
    setErrorMessage(null)
    try {
      const [childRes, invRes] = await Promise.all([
        getChildProfiles(householdId),
        getMyPendingGuardianInvitations(householdId),
      ])
      setChildren(childRes.children)
      setPendingInvitations(invRes.invitations)
    } catch (err: unknown) {
      setErrorMessage(
        err instanceof Error ? err.message : 'Unable to load managed profiles.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [householdId, isFixture])

  useEffect(() => {
    let ignore = false
    if (!isFixture) {
      Promise.all([
        getChildProfiles(householdId),
        getMyPendingGuardianInvitations(householdId),
      ])
        .then(([childRes, invRes]) => {
          if (!ignore) {
            setChildren(childRes.children)
            setPendingInvitations(invRes.invitations)
          }
        })
        .catch((err: unknown) => {
          if (!ignore) {
            setErrorMessage(
              err instanceof Error ? err.message : 'Unable to load managed profiles.'
            )
          }
        })
    }
    return () => {
      ignore = true
    }
  }, [householdId, isFixture])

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

  const otherEligibleMembers = members.filter((m) => !m.is_current_user)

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
              color: 'var(--color-ink-secondary)',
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
                  <div style={{ fontSize: '0.875rem', fontWeight: 600, color: 'var(--color-ink-primary)' }}>
                    {inv.child_display_name}
                  </div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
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
        <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--color-ink-muted)' }}>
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
                        backgroundColor: 'var(--color-warm-muted)',
                        padding: '0.125rem 0.375rem',
                        borderRadius: '4px',
                        color: 'var(--color-ink-secondary)',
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
            color: 'var(--color-ink-muted)',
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
              backgroundColor: 'var(--color-warm-surface)',
              borderRadius: '8px',
              maxWidth: '440px',
              width: '100%',
              padding: '1.5rem',
              boxShadow: '0 10px 25px rgba(0, 0, 0, 0.1)',
            }}
          >
            <h2
              id="create-child-title"
              style={{
                margin: '0 0 0.5rem 0',
                fontSize: '1.25rem',
                color: 'var(--color-ink-primary)',
              }}
            >
              Add a managed child profile
            </h2>
            <p
              style={{
                margin: '0 0 1rem 0',
                fontSize: '0.875rem',
                color: 'var(--color-ink-secondary)',
                lineHeight: 1.4,
              }}
            >
              Profiles are minimal and private. Children do not receive passwords or accounts.
            </p>

            <form onSubmit={handleCreateSubmit}>
              <div className="input-group" style={{ marginBottom: '0.875rem' }}>
                <label htmlFor="create-child-name" className="input-label">
                  Child display name
                </label>
                <input
                  id="create-child-name"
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
                <label htmlFor="create-child-age-group" className="input-label">
                  Age group (optional)
                </label>
                <select
                  id="create-child-age-group"
                  className="text-input"
                  value={createAgeGroup}
                  onChange={(e) => setCreateAgeGroup(e.target.value)}
                  disabled={isCreating}
                >
                  <option value="">None / prefer not to say</option>
                  <option value="infant">Infant</option>
                  <option value="toddler">Toddler</option>
                  <option value="child">Child</option>
                  <option value="teen">Teen</option>
                </select>
              </div>

              <div
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: '0.5rem',
                  marginBottom: '1rem',
                  fontSize: '0.8125rem',
                  color: 'var(--color-ink-secondary)',
                }}
              >
                <input
                  id="create-child-confirm"
                  type="checkbox"
                  checked={confirmManagement}
                  onChange={(e) => setConfirmManagement(e.target.checked)}
                  disabled={isCreating}
                  style={{ marginTop: '0.2rem' }}
                />
                <label htmlFor="create-child-confirm">
                  I confirm that I am an adult member of this household and will manage this child’s
                  profile and permissions as an active guardian.
                </label>
              </div>

              {createError && (
                <div
                  className="status-banner status-banner-error"
                  style={{ marginBottom: '1rem' }}
                >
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
                  style={{ width: 'auto', padding: '0.5rem 1rem' }}
                  disabled={isCreating}
                >
                  {isCreating ? 'Creating...' : 'Create Child Profile'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Child Profile Details & Guardianship Modal */}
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
            if (e.target === e.currentTarget && !isEditing && !isProposing && !isArchiving) {
              setDetailModalOpen(false)
            }
          }}
        >
          <div
            style={{
              backgroundColor: 'var(--color-warm-surface)',
              borderRadius: '8px',
              maxWidth: '520px',
              width: '100%',
              maxHeight: '90vh',
              overflowY: 'auto',
              padding: '1.5rem',
              boxShadow: '0 10px 25px rgba(0, 0, 0, 0.1)',
            }}
          >
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-start',
                marginBottom: '1rem',
              }}
            >
              <div>
                <h2
                  id="detail-child-title"
                  style={{
                    margin: 0,
                    fontSize: '1.25rem',
                    color: 'var(--color-ink-primary)',
                  }}
                >
                  {selectedChildDetail.child.display_name}
                </h2>
                <div style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                  Version {selectedChildDetail.child.version} · Managed Profile
                </div>
              </div>
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => setDetailModalOpen(false)}
              >
                ✕
              </button>
            </div>

            {/* Edit Info Form */}
            <form onSubmit={handleEditSubmit} style={{ marginBottom: '1.5rem' }}>
              <h3 style={{ fontSize: '0.9375rem', margin: '0 0 0.5rem 0' }}>
                Profile details
              </h3>
              <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.5rem' }}>
                <input
                  type="text"
                  className="text-input"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  placeholder="Display name"
                  disabled={isEditing}
                  style={{ flex: 2 }}
                />
                <select
                  className="text-input"
                  value={editAgeGroup}
                  onChange={(e) => setEditAgeGroup(e.target.value)}
                  disabled={isEditing}
                  style={{ flex: 1 }}
                >
                  <option value="">Age group</option>
                  <option value="infant">Infant</option>
                  <option value="toddler">Toddler</option>
                  <option value="child">Child</option>
                  <option value="teen">Teen</option>
                </select>
              </div>

              {editError && (
                <div
                  className="status-banner status-banner-error"
                  style={{ marginBottom: '0.5rem' }}
                >
                  <span>{editError}</span>
                </div>
              )}

              <button
                type="submit"
                className="card-action-btn"
                disabled={isEditing}
                style={{ fontSize: '0.75rem' }}
              >
                {isEditing ? 'Saving...' : 'Update Details'}
              </button>
            </form>

            {/* Guardians List */}
            <div style={{ marginBottom: '1.5rem' }}>
              <h3 style={{ fontSize: '0.9375rem', margin: '0 0 0.5rem 0' }}>
                Authorized guardians ({selectedChildDetail.guardians.length})
              </h3>
              <div
                style={{
                  border: '1px solid var(--color-warm-border)',
                  borderRadius: '6px',
                  backgroundColor: '#fff',
                }}
              >
                {selectedChildDetail.guardians.map((g) => (
                  <div
                    key={g.user_id}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      padding: '0.5rem 0.75rem',
                      borderBottom: '1px solid var(--color-warm-border)',
                      fontSize: '0.8125rem',
                    }}
                  >
                    <div>
                      <span style={{ fontWeight: 600 }}>{g.display_name}</span>
                      {g.is_current_user && (
                        <span className="you-badge" style={{ marginLeft: '0.375rem' }}>
                          You
                        </span>
                      )}
                    </div>
                    <span style={{ color: 'var(--color-ink-muted)', fontSize: '0.75rem' }}>
                      Active guardian
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Propose Another Guardian Form */}
            <div
              style={{
                backgroundColor: 'var(--color-warm-muted)',
                padding: '1rem',
                borderRadius: '6px',
                marginBottom: '1.5rem',
              }}
            >
              <h3 style={{ fontSize: '0.875rem', margin: '0 0 0.5rem 0' }}>
                Propose another adult member as guardian
              </h3>
              <p
                style={{
                  margin: '0 0 0.75rem 0',
                  fontSize: '0.75rem',
                  color: 'var(--color-ink-secondary)',
                }}
              >
                Requires re-authentication. The member will receive an invitation to accept.
              </p>

              <form onSubmit={handleProposeGuardian}>
                <div style={{ marginBottom: '0.5rem' }}>
                  <select
                    className="text-input"
                    value={proposeAdultId}
                    onChange={(e) => setProposeAdultId(e.target.value)}
                    disabled={isProposing}
                  >
                    <option value="">Select active household member</option>
                    {otherEligibleMembers.map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.display_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div style={{ marginBottom: '0.5rem' }}>
                  <input
                    type="password"
                    className="text-input"
                    value={proposePassword}
                    onChange={(e) => setProposePassword(e.target.value)}
                    placeholder="Confirm your password"
                    disabled={isProposing}
                    autoComplete="current-password"
                  />
                </div>

                {proposeError && (
                  <div
                    className="status-banner status-banner-error"
                    style={{ marginBottom: '0.5rem' }}
                  >
                    <span>{proposeError}</span>
                  </div>
                )}
                {proposeSuccess && (
                  <div
                    className="status-banner status-banner-success"
                    style={{ marginBottom: '0.5rem' }}
                  >
                    <span>{proposeSuccess}</span>
                  </div>
                )}

                <button
                  type="submit"
                  className="card-action-btn"
                  disabled={isProposing}
                  style={{ fontSize: '0.75rem' }}
                >
                  {isProposing ? 'Sending invitation...' : 'Send Guardian Invitation'}
                </button>
              </form>
            </div>

            {/* Danger Zone: Relinquish / Archive */}
            <div
              style={{
                borderTop: '1px solid var(--color-warm-border)',
                paddingTop: '1rem',
              }}
            >
              <h3
                style={{
                  fontSize: '0.875rem',
                  margin: '0 0 0.5rem 0',
                  color: '#b91c1c',
                }}
              >
                Guardianship & Profile Lifecycle
              </h3>

              {/* Relinquish guardianship */}
              {!showRelinquishConfirm ? (
                <button
                  type="button"
                  className="inline-action-btn"
                  style={{ color: '#b91c1c', fontSize: '0.8125rem', marginRight: '1rem' }}
                  onClick={() => setShowRelinquishConfirm(true)}
                >
                  Relinquish my guardianship
                </button>
              ) : (
                <div
                  style={{
                    backgroundColor: '#fff',
                    border: '1px solid #fecaca',
                    padding: '0.75rem',
                    borderRadius: '6px',
                    marginBottom: '1rem',
                  }}
                >
                  <p style={{ margin: '0 0 0.5rem 0', fontSize: '0.8125rem', color: '#991b1b' }}>
                    Relinquishing removes your access to this child’s profile. If you are the last
                    active guardian, another guardian must accept first or the profile must be archived.
                  </p>
                  <input
                    type="password"
                    className="text-input"
                    value={relinquishPassword}
                    onChange={(e) => setRelinquishPassword(e.target.value)}
                    placeholder="Confirm your password"
                    disabled={isRelinquishing}
                    style={{ marginBottom: '0.5rem' }}
                  />
                  {relinquishError && (
                    <div
                      className="status-banner status-banner-error"
                      style={{ marginBottom: '0.5rem' }}
                    >
                      <span>{relinquishError}</span>
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    <button
                      type="button"
                      className="inline-action-btn"
                      onClick={() => setShowRelinquishConfirm(false)}
                      disabled={isRelinquishing}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="submit-btn"
                      style={{
                        backgroundColor: '#b91c1c',
                        borderColor: '#b91c1c',
                        width: 'auto',
                        padding: '0.25rem 0.75rem',
                        fontSize: '0.75rem',
                      }}
                      onClick={handleRelinquish}
                      disabled={isRelinquishing}
                    >
                      {isRelinquishing ? 'Confirming...' : 'Confirm Relinquishment'}
                    </button>
                  </div>
                </div>
              )}

              {/* Archive Profile */}
              {!showArchiveConfirm ? (
                <button
                  type="button"
                  className="inline-action-btn"
                  style={{ color: '#b91c1c', fontSize: '0.8125rem' }}
                  onClick={() => setShowArchiveConfirm(true)}
                >
                  Archive child profile
                </button>
              ) : (
                <div
                  style={{
                    backgroundColor: '#fff',
                    border: '1px solid #fecaca',
                    padding: '0.75rem',
                    borderRadius: '6px',
                    marginTop: '0.5rem',
                  }}
                >
                  <p style={{ margin: '0 0 0.5rem 0', fontSize: '0.8125rem', color: '#991b1b' }}>
                    Archiving hides this child profile from active household lists and cancels
                    pending guardian invitations. It does not permanently delete records.
                  </p>
                  <input
                    type="password"
                    className="text-input"
                    value={archivePassword}
                    onChange={(e) => setArchivePassword(e.target.value)}
                    placeholder="Confirm your password"
                    disabled={isArchiving}
                    style={{ marginBottom: '0.5rem' }}
                  />
                  {archiveError && (
                    <div
                      className="status-banner status-banner-error"
                      style={{ marginBottom: '0.5rem' }}
                    >
                      <span>{archiveError}</span>
                    </div>
                  )}
                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    <button
                      type="button"
                      className="inline-action-btn"
                      onClick={() => setShowArchiveConfirm(false)}
                      disabled={isArchiving}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="submit-btn"
                      style={{
                        backgroundColor: '#b91c1c',
                        borderColor: '#b91c1c',
                        width: 'auto',
                        padding: '0.25rem 0.75rem',
                        fontSize: '0.75rem',
                      }}
                      onClick={handleArchiveProfile}
                      disabled={isArchiving}
                    >
                      {isArchiving ? 'Archiving...' : 'Confirm Archive'}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
