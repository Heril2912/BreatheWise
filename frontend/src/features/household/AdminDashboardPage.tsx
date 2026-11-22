import { useState, useEffect, useCallback } from 'react'
import { HouseholdShell } from './HouseholdShell'
import { getInitials } from '../../shared/formatters'
import { ManagedProfilesSection } from './ManagedProfilesSection'
import {
  createInvitation,
  getInvitations,
  revokeInvitation,
  changeMemberRole,
  removeMember,
  type InvitationMetadata,
} from '../../api/households'
import './AdminDashboardPage.css'

export interface HouseholdAdminViewModel {
  household: {
    id: string
    name: string
    timezone: string
    createdAt: string
  }
  currentUser: {
    id: string
    displayName: string
    role: 'administrator'
  }
  members: Array<{
    id: string
    displayName: string
    role: 'administrator' | 'member'
    isCurrentUser: boolean
    status: 'active'
  }>
  invitations?: Array<{
    id: string
    label: string
    createdAt: string
    expiresAt: string
    status: 'pending'
  }>
}

interface AdminDashboardPageProps {
  onNavigate: (route: string) => void
  data?: HouseholdAdminViewModel
  availableHouseholds?: Array<{ id: string; name: string; timezone: string }>
  onSelectHousehold?: (householdId: string) => void
  onMembersChanged?: () => void
  onHouseholdLeaveSuccess?: () => void
  isFixture?: boolean
}

// Synthetic default fixture data for development view
const DEFAULT_FIXTURE_DATA: HouseholdAdminViewModel = {
  household: {
    id: 'hh-sharma-123',
    name: 'Sharma Residence',
    timezone: 'Asia/Kolkata',
    createdAt: '2026-11-20',
  },
  currentUser: {
    id: 'usr-1',
    displayName: 'Priya Sharma',
    role: 'administrator',
  },
  members: [
    {
      id: 'usr-1',
      displayName: 'Priya Sharma',
      role: 'administrator',
      isCurrentUser: true,
      status: 'active',
    },
    {
      id: 'usr-2',
      displayName: 'Rajesh Sharma',
      role: 'member',
      isCurrentUser: false,
      status: 'active',
    },
  ],
  invitations: [
    {
      id: 'inv-1',
      label: 'Invitation code (active)',
      createdAt: '2026-11-21',
      expiresAt: 'In 5 days (2026-11-27)',
      status: 'pending',
    },
  ],
}

export function AdminDashboardPage({
  onNavigate,
  data = DEFAULT_FIXTURE_DATA,
  availableHouseholds = [],
  onSelectHousehold,
  onMembersChanged,
  onHouseholdLeaveSuccess,
  isFixture = false,
}: AdminDashboardPageProps) {
  const [inviteModalOpen, setInviteModalOpen] = useState(false)
  const [generatedToken, setGeneratedToken] = useState<string | null>(null)
  const [inviteError, setInviteError] = useState<string | null>(null)
  const [isGeneratingInvite, setIsGeneratingInvite] = useState(false)
  const [copiedToken, setCopiedToken] = useState(false)

  // Real invitations list
  const [liveInvitations, setLiveInvitations] = useState<InvitationMetadata[]>([])
  const [isRevokingId, setIsRevokingId] = useState<string | null>(null)
  const [revokeError, setRevokeError] = useState<string | null>(null)

  // Member administration modal state
  const [adminTargetUser, setAdminTargetUser] = useState<{
    id: string
    displayName: string
    currentRole: 'administrator' | 'member'
    action: 'promote' | 'demote' | 'remove'
  } | null>(null)
  const [adminPassword, setAdminPassword] = useState('')
  const [adminError, setAdminError] = useState<string | null>(null)
  const [isAdminSubmitting, setIsAdminSubmitting] = useState(false)

  const fetchInvitations = useCallback(async () => {
    if (isFixture) return
    try {
      const res = await getInvitations(data.household.id)
      setLiveInvitations(res.invitations)
    } catch {
      setLiveInvitations([])
    }
  }, [data.household.id, isFixture])

  useEffect(() => {
    let ignore = false
    if (!isFixture) {
      getInvitations(data.household.id)
        .then((res) => {
          if (!ignore) {
            setLiveInvitations(res.invitations)
          }
        })
        .catch(() => {
          if (!ignore) {
            setLiveInvitations([])
          }
        })
    }
    return () => {
      ignore = true
    }
  }, [data.household.id, isFixture])

  const handleGenerateInvite = async () => {
    setIsGeneratingInvite(true)
    setInviteError(null)
    setGeneratedToken(null)
    setCopiedToken(false)
    try {
      const res = await createInvitation(data.household.id)
      setGeneratedToken(res.token)
      await fetchInvitations()
    } catch (err: unknown) {
      setInviteError(
        err instanceof Error ? err.message : 'Unable to create invitation.'
      )
    } finally {
      setIsGeneratingInvite(false)
    }
  }

  const handleRevokeInvite = async (invitationId: string) => {
    setIsRevokingId(invitationId)
    setRevokeError(null)
    try {
      await revokeInvitation(data.household.id, invitationId)
      await fetchInvitations()
    } catch (err: unknown) {
      setRevokeError(
        err instanceof Error ? err.message : 'Unable to revoke invitation.'
      )
    } finally {
      setIsRevokingId(null)
    }
  }

  const handleConfirmMemberAdmin = async () => {
    if (!adminTargetUser) return
    if (!adminPassword) {
      setAdminError('Please enter your current password.')
      return
    }

    setIsAdminSubmitting(true)
    setAdminError(null)
    try {
      if (adminTargetUser.action === 'remove') {
        await removeMember(data.household.id, adminTargetUser.id, adminPassword)
      } else {
        const newRole = adminTargetUser.action === 'promote' ? 'administrator' : 'member'
        await changeMemberRole(data.household.id, adminTargetUser.id, newRole, adminPassword)
      }
      setAdminTargetUser(null)
      setAdminPassword('')
      if (onMembersChanged) {
        onMembersChanged()
      }
    } catch (err: unknown) {
      setAdminError(err instanceof Error ? err.message : 'Action failed.')
    } finally {
      setIsAdminSubmitting(false)
    }
  }

  const hasMultipleAdults =
    data.members.filter((m) => m.role === 'member' || m.role === 'administrator').length > 1

  return (
    <HouseholdShell
      household={data.household}
      availableHouseholds={availableHouseholds}
      onSelectHousehold={onSelectHousehold}
      currentUser={data.currentUser}
      members={data.members.map((m) => ({
        user_id: m.id,
        display_name: m.displayName,
        role: m.role,
        is_current_user: m.isCurrentUser,
      }))}
      onNavigate={onNavigate}
      onHouseholdLeaveSuccess={onHouseholdLeaveSuccess}
      isFixture={isFixture}
      fixtureNoticeText="Viewing the household administrator dashboard with synthetic fixture data. Excluded from production builds."
    >
      <div className="page-header">
        <h1 className="page-title">Household overview</h1>
        <p className="page-subtitle">
          Manage household membership and review coordinated daily setup.
        </p>
      </div>

      <div className="dashboard-grid">
        {/* 1. Setup Checklist */}
        <section className="dashboard-card" aria-labelledby="checklist-heading">
          <h2 id="checklist-heading" className="card-heading" style={{ marginBottom: '1rem' }}>
            Setup checklist
          </h2>
          <div className="checklist-container">
            <div className="checklist-item">
              <span className="checklist-check" aria-hidden="true">✓</span>
              <span className="checklist-text-done">
                Household established ({data.household.name})
              </span>
            </div>
            <div className="checklist-item">
              <span className="checklist-check" aria-hidden="true">✓</span>
              <span className="checklist-text-done">
                Time zone configured ({data.household.timezone})
              </span>
            </div>
            <div className="checklist-item">
              {hasMultipleAdults ? (
                <>
                  <span className="checklist-check" aria-hidden="true">✓</span>
                  <span className="checklist-text-done">Adult member joined</span>
                </>
              ) : (
                <>
                  <span className="checklist-pending" aria-hidden="true">○</span>
                  <span className="checklist-text-todo">
                    Invite another adult member to collaborate on daily plans and clean journeys.
                  </span>
                </>
              )}
            </div>
          </div>
        </section>

        {/* 2. Permitted Member Directory */}
        <section className="dashboard-card" aria-labelledby="members-heading">
          <div className="card-header-row">
            <h2 id="members-heading" className="card-heading">
              Household members ({data.members.length})
            </h2>
            <button
              type="button"
              className="card-action-btn"
              onClick={() => {
                setGeneratedToken(null)
                setInviteError(null)
                setInviteModalOpen(true)
              }}
            >
              Invite adult
            </button>
          </div>

          <div className="members-list" role="list">
            {data.members.map((member) => (
              <div key={member.id} className="member-row" role="listitem">
                <div className="member-info-cell">
                  <div className="member-avatar" aria-hidden="true">
                    {getInitials(member.displayName)}
                  </div>
                  <div>
                    <span className="member-name">{member.displayName}</span>
                    {member.isCurrentUser && (
                      <span className="you-badge">You</span>
                    )}
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                  <span
                    className={`member-role-badge ${
                      member.role === 'administrator' ? 'member-role-admin' : ''
                    }`}
                  >
                    {member.role === 'administrator' ? 'Administrator' : 'Member'}
                  </span>

                  {!isFixture && !member.isCurrentUser && (
                    <div style={{ display: 'flex', gap: '0.25rem' }}>
                      {member.role === 'member' ? (
                        <button
                          type="button"
                          className="inline-action-btn"
                          style={{ fontSize: '0.75rem', padding: '0.2rem 0.4rem' }}
                          onClick={() => {
                            setAdminTargetUser({
                              id: member.id,
                              displayName: member.displayName,
                              currentRole: 'member',
                              action: 'promote',
                            })
                            setAdminPassword('')
                            setAdminError(null)
                          }}
                        >
                          Promote
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="inline-action-btn"
                          style={{ fontSize: '0.75rem', padding: '0.2rem 0.4rem' }}
                          onClick={() => {
                            setAdminTargetUser({
                              id: member.id,
                              displayName: member.displayName,
                              currentRole: 'administrator',
                              action: 'demote',
                            })
                            setAdminPassword('')
                            setAdminError(null)
                          }}
                        >
                          Demote
                        </button>
                      )}
                      <button
                        type="button"
                        className="inline-action-btn"
                        style={{ fontSize: '0.75rem', padding: '0.2rem 0.4rem', color: '#b91c1c' }}
                        onClick={() => {
                          setAdminTargetUser({
                            id: member.id,
                            displayName: member.displayName,
                            currentRole: member.role,
                            action: 'remove',
                          })
                          setAdminPassword('')
                          setAdminError(null)
                        }}
                      >
                        Remove
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div style={{ marginTop: '0.875rem', fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
            Each adult controls their private profile and credentials. Administrators manage household access only.
          </div>
        </section>

        {/* 3. Pending Invitations */}
        <section className="dashboard-card" aria-labelledby="invitations-heading">
          <div className="card-header-row">
            <h2 id="invitations-heading" className="card-heading">
              Pending invitations ({
                isFixture
                  ? (data.invitations ? data.invitations.length : 0)
                  : liveInvitations.filter((i) => i.status === 'pending').length
              })
            </h2>
          </div>

          {revokeError && (
            <div className="status-banner status-banner-error" style={{ marginBottom: '0.75rem' }}>
              <span>{revokeError}</span>
            </div>
          )}

          {isFixture && data.invitations && data.invitations.length > 0 ? (
            <div className="members-list" role="list">
              {data.invitations.map((inv) => (
                <div key={inv.id} className="invitation-row" role="listitem">
                  <div>
                    <div className="invitation-label">{inv.label}</div>
                    <div className="invitation-expiry">Expires: {inv.expiresAt}</div>
                  </div>
                  <span className="invitation-status-badge">Pending acceptance</span>
                </div>
              ))}
            </div>
          ) : !isFixture && liveInvitations.length > 0 ? (
            <div className="members-list" role="list">
              {liveInvitations.map((inv) => (
                <div key={inv.id} className="invitation-row" role="listitem">
                  <div>
                    <div className="invitation-label">Invitation (Member role)</div>
                    <div className="invitation-expiry">
                      Expires: {new Date(inv.expires_at).toLocaleDateString()}
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                    <span
                      className={`invitation-status-badge ${
                        inv.status === 'pending'
                          ? ''
                          : inv.status === 'accepted'
                          ? 'member-role-admin'
                          : ''
                      }`}
                      style={inv.status === 'revoked' || inv.status === 'expired' ? { opacity: 0.6 } : {}}
                    >
                      {inv.status === 'pending'
                        ? 'Pending acceptance'
                        : inv.status === 'accepted'
                        ? 'Accepted'
                        : inv.status === 'expired'
                        ? 'Expired'
                        : 'Revoked'}
                    </span>
                    {inv.status === 'pending' && (
                      <button
                        type="button"
                        className="inline-action-btn"
                        style={{ fontSize: '0.75rem', color: '#b91c1c' }}
                        disabled={isRevokingId === inv.id}
                        onClick={() => handleRevokeInvite(inv.id)}
                      >
                        {isRevokingId === inv.id ? 'Revoking...' : 'Revoke'}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--color-ink-muted)', lineHeight: 1.5 }}>
              No active invitations. Click &quot;Invite adult&quot; above to generate a secure joining token.
            </p>
          )}
        </section>

        {/* 4. Managed Child Profiles (Phase 1C.3) */}
        <ManagedProfilesSection
          householdId={data.household.id}
          householdName={data.household.name}
          members={data.members.map((m) => ({
            user_id: m.id,
            display_name: m.displayName,
            role: m.role,
            is_current_user: m.isCurrentUser,
          }))}
          isFixture={isFixture}
        />

        {/* 5. Upcoming Domain Feature Areas (Secondary & Informational) */}
        <section className="dashboard-card" aria-labelledby="features-heading">
          <h2 id="features-heading" className="card-heading" style={{ marginBottom: '0.75rem' }}>
            Upcoming capabilities
          </h2>
          <p style={{ margin: '0 0 1rem 0', fontSize: '0.8125rem', color: 'var(--color-ink-secondary)' }}>
            Coordinated family tools connecting to your household space:
          </p>

          <div className="features-grid">
            <div className="feature-intro-card">
              <h3 className="feature-title">Family Day Planner</h3>
              <p className="feature-desc">
                Coordinate fixed commitments and flexible routines with privacy-protected availability.
              </p>
            </div>
            <div className="feature-intro-card">
              <h3 className="feature-title">Sustainable Journeys</h3>
              <p className="feature-desc">
                Shared ride opportunities with eco-first routing and transparent household comparisons.
              </p>
            </div>
            <div className="feature-intro-card">
              <h3 className="feature-title">Home Air Action Plan</h3>
              <p className="feature-desc">
                Evidence-backed indoor air guidance personalized to your dwelling and equipment.
              </p>
            </div>
          </div>
        </section>
      </div>

      {/* Accessible Invite Modal */}
      {inviteModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="invite-modal-title"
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
            if (e.target === e.currentTarget && !isGeneratingInvite) setInviteModalOpen(false)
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
            <h2 id="invite-modal-title" style={{ margin: '0 0 0.5rem 0', fontSize: '1.25rem', color: 'var(--color-ink-primary)' }}>
              Invite an adult member
            </h2>

            {isFixture ? (
              <>
                <p style={{ margin: '0 0 1.25rem 0', fontSize: '0.875rem', color: 'var(--color-ink-secondary)', lineHeight: 1.5 }}>
                  Synthetic preview mode. In live mode, this generates a secure token for an adult to join {data.household.name}.
                </p>
                <button
                  type="button"
                  className="submit-btn"
                  onClick={() => setInviteModalOpen(false)}
                >
                  Close
                </button>
              </>
            ) : !generatedToken ? (
              <>
                <p style={{ margin: '0 0 1rem 0', fontSize: '0.875rem', color: 'var(--color-ink-secondary)', lineHeight: 1.5 }}>
                  Generate a secure single-use invitation token. Share it directly with the adult you want to invite.
                </p>

                <div
                  style={{
                    backgroundColor: 'var(--color-warm-muted)',
                    padding: '0.75rem',
                    borderRadius: '6px',
                    fontSize: '0.8125rem',
                    color: 'var(--color-ink-muted)',
                    marginBottom: '1rem',
                    lineHeight: 1.4,
                  }}
                >
                  <strong>Privacy notice:</strong> BreatheWise does not send emails. You must copy and share this token privately.
                </div>

                {inviteError && (
                  <div className="status-banner status-banner-error" style={{ marginBottom: '1rem' }}>
                    <span>{inviteError}</span>
                  </div>
                )}

                <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
                  <button
                    type="button"
                    className="inline-action-btn"
                    onClick={() => setInviteModalOpen(false)}
                    disabled={isGeneratingInvite}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="submit-btn"
                    style={{ width: 'auto', padding: '0.5rem 1rem' }}
                    onClick={handleGenerateInvite}
                    disabled={isGeneratingInvite}
                  >
                    {isGeneratingInvite ? 'Generating...' : 'Create Invitation'}
                  </button>
                </div>
              </>
            ) : (
              <>
                <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.875rem', color: 'var(--color-ink-secondary)' }}>
                  Share this invitation token with the adult you are inviting. It expires in 7 days and can only be used once.
                </p>

                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    backgroundColor: '#fff',
                    border: '1px solid var(--color-warm-border)',
                    borderRadius: '6px',
                    padding: '0.5rem 0.75rem',
                    fontFamily: 'monospace',
                    fontSize: '0.875rem',
                    wordBreak: 'break-all',
                    marginBottom: '1rem',
                  }}
                >
                  <span style={{ flex: 1, userSelect: 'all' }}>{generatedToken}</span>
                </div>

                <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
                  <button
                    type="button"
                    className="card-action-btn"
                    onClick={() => {
                      navigator.clipboard.writeText(generatedToken)
                      setCopiedToken(true)
                      setTimeout(() => setCopiedToken(false), 2000)
                    }}
                  >
                    {copiedToken ? 'Copied!' : 'Copy token'}
                  </button>
                  <button
                    type="button"
                    className="submit-btn"
                    style={{ width: 'auto', padding: '0.5rem 1rem' }}
                    onClick={() => {
                      setInviteModalOpen(false)
                      setGeneratedToken(null)
                    }}
                  >
                    Done
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Member Administration (Promote/Demote/Remove) Confirmation Modal */}
      {adminTargetUser && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="member-admin-title"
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
            if (e.target === e.currentTarget && !isAdminSubmitting) setAdminTargetUser(null)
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
            <h2 id="member-admin-title" style={{ margin: '0 0 0.5rem 0', fontSize: '1.25rem', color: 'var(--color-ink-primary)' }}>
              {adminTargetUser.action === 'remove'
                ? `Remove ${adminTargetUser.displayName}?`
                : adminTargetUser.action === 'promote'
                ? `Promote ${adminTargetUser.displayName} to Administrator?`
                : `Demote ${adminTargetUser.displayName} to Member?`}
            </h2>

            <p style={{ margin: '0 0 1rem 0', fontSize: '0.875rem', color: 'var(--color-ink-secondary)', lineHeight: 1.5 }}>
              {adminTargetUser.action === 'remove'
                ? `This will revoke ${adminTargetUser.displayName}'s access to this household. Their personal account and private data are not deleted.`
                : adminTargetUser.action === 'promote'
                ? `${adminTargetUser.displayName} will be granted full administrative rights to invite, promote, and manage members in this household.`
                : `${adminTargetUser.displayName} will become an ordinary member and lose administrative privileges in this household.`}
            </p>

            <div className="input-group" style={{ marginBottom: '1rem' }}>
              <label htmlFor="admin-reauth-password" className="input-label">
                Confirm your administrator password
              </label>
              <input
                id="admin-reauth-password"
                type="password"
                className="text-input"
                value={adminPassword}
                onChange={(e) => {
                  setAdminPassword(e.target.value)
                  if (adminError) setAdminError(null)
                }}
                placeholder="Enter your current password"
                disabled={isAdminSubmitting}
                autoComplete="current-password"
              />
            </div>

            {adminError && (
              <div className="status-banner status-banner-error" style={{ marginBottom: '1rem' }}>
                <span>{adminError}</span>
              </div>
            )}

            <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => setAdminTargetUser(null)}
                disabled={isAdminSubmitting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="submit-btn"
                style={{
                  width: 'auto',
                  padding: '0.5rem 1rem',
                  backgroundColor: adminTargetUser.action === 'remove' ? '#b91c1c' : undefined,
                  borderColor: adminTargetUser.action === 'remove' ? '#b91c1c' : undefined,
                }}
                disabled={isAdminSubmitting}
                onClick={handleConfirmMemberAdmin}
              >
                {isAdminSubmitting
                  ? 'Saving...'
                  : adminTargetUser.action === 'remove'
                  ? 'Confirm Removal'
                  : 'Confirm Role Change'}
              </button>
            </div>
          </div>
        </div>
      )}
    </HouseholdShell>
  )
}
