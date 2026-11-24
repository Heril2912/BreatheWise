import { useState, useEffect, useCallback, useRef } from 'react'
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
import { ApiError } from '../../api/client'
import { TypedAssistantSection } from '../planner/TypedAssistantSection'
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

// Synthetic default fixture data for development inspection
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
      expiresAt: '2026-11-28',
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
  // Modal states
  const [inviteModalOpen, setInviteModalOpen] = useState(false)
  const [generatedToken, setGeneratedToken] = useState<string | null>(null)
  const [inviteError, setInviteError] = useState<string | null>(null)
  const [isGeneratingInvite, setIsGeneratingInvite] = useState(false)
  const [copiedToken, setCopiedToken] = useState(false)
  const [clipboardError, setClipboardError] = useState<string | null>(null)

  // Real invitations state
  const [liveInvitations, setLiveInvitations] = useState<InvitationMetadata[]>([])
  const [isLoadingInvitations, setIsLoadingInvitations] = useState(false)
  const [invitationsLoadError, setInvitationsLoadError] = useState<string | null>(null)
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

  // In-page feedback / notification
  const [pageNotification, setPageNotification] = useState<{
    type: 'success' | 'error'
    message: string
  } | null>(null)

  // Collapsible checklist state (user can collapse or if all items complete)
  const [checklistDismissed, setChecklistDismissed] = useState(false)

  // Button ref for focus restoration
  const inviteButtonRef = useRef<HTMLButtonElement>(null)
  const lastActionMemberButtonRef = useRef<HTMLButtonElement | null>(null)

  // Request generation ref for race isolation
  const inviteReqGen = useRef(0)
  const abortControllerRef = useRef<AbortController | null>(null)

  const fetchInvitations = useCallback(async () => {
    if (isFixture) return
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    const controller = new AbortController()
    abortControllerRef.current = controller
    const currentGen = ++inviteReqGen.current

    setIsLoadingInvitations(true)
    setInvitationsLoadError(null)
    try {
      const res = await getInvitations(data.household.id, controller.signal)
      if (currentGen === inviteReqGen.current) {
        setLiveInvitations(res.invitations)
      }
    } catch (err: unknown) {
      if (err instanceof ApiError && err.isAborted) return // Ignore normal cancellations
      if (currentGen === inviteReqGen.current) {
        setLiveInvitations([])
        setInvitationsLoadError(
          err instanceof Error ? err.message : 'Unable to load invitations.'
        )
      }
    } finally {
      if (currentGen === inviteReqGen.current) {
        setIsLoadingInvitations(false)
      }
    }
  }, [data.household.id, isFixture])

  useEffect(() => {
    let ignore = false
    if (!isFixture) {
      const controller = new AbortController()
      abortControllerRef.current = controller
      const currentGen = ++inviteReqGen.current

      getInvitations(data.household.id, controller.signal)
        .then((res) => {
          if (!ignore && currentGen === inviteReqGen.current) {
            setLiveInvitations(res.invitations)
            setIsLoadingInvitations(false)
          }
        })
        .catch((err: unknown) => {
          if (err instanceof ApiError && err.isAborted) return
          if (!ignore && currentGen === inviteReqGen.current) {
            setLiveInvitations([])
            setInvitationsLoadError(
              err instanceof Error ? err.message : 'Unable to load invitations.'
            )
            setIsLoadingInvitations(false)
          }
        })
    }
    return () => {
      ignore = true
      if (abortControllerRef.current) {
        abortControllerRef.current.abort()
      }
    }
  }, [data.household.id, isFixture])

  const handleOpenInviteModal = () => {
    setGeneratedToken(null)
    setInviteError(null)
    setCopiedToken(false)
    setClipboardError(null)
    setInviteModalOpen(true)
  }

  const handleCloseInviteModal = () => {
    setInviteModalOpen(false)
    setGeneratedToken(null)
    setCopiedToken(false)
    setClipboardError(null)
    inviteButtonRef.current?.focus()
  }

  const handleGenerateInvite = async () => {
    setIsGeneratingInvite(true)
    setInviteError(null)
    setGeneratedToken(null)
    setCopiedToken(false)
    setClipboardError(null)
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

  const handleCopyToken = async () => {
    if (!generatedToken) return
    setClipboardError(null)
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(generatedToken)
        setCopiedToken(true)
        setTimeout(() => setCopiedToken(false), 2500)
      } else {
        throw new Error('Clipboard API unavailable in this browser environment.')
      }
    } catch {
      setClipboardError('Could not automatically copy. Please select and copy the token manually.')
    }
  }

  const handleRevokeInvite = async (invitationId: string) => {
    setIsRevokingId(invitationId)
    setRevokeError(null)
    try {
      const res = await revokeInvitation(data.household.id, invitationId)
      await fetchInvitations()
      setPageNotification({
        type: 'success',
        message: res.message || 'Invitation was revoked.',
      })
      setTimeout(() => setPageNotification(null), 4000)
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
      let resultMsg = ''
      if (adminTargetUser.action === 'remove') {
        const res = await removeMember(data.household.id, adminTargetUser.id, adminPassword)
        resultMsg = res.message || `${adminTargetUser.displayName} was removed from the household.`
      } else {
        const newRole = adminTargetUser.action === 'promote' ? 'administrator' : 'member'
        const res = await changeMemberRole(data.household.id, adminTargetUser.id, newRole, adminPassword)
        resultMsg = res.message || `Role updated for ${adminTargetUser.displayName}.`
      }
      setAdminTargetUser(null)
      setAdminPassword('')
      setPageNotification({
        type: 'success',
        message: resultMsg,
      })
      setTimeout(() => setPageNotification(null), 4000)
      if (onMembersChanged) {
        onMembersChanged()
      }
    } catch (err: unknown) {
      setAdminError(err instanceof Error ? err.message : 'Action failed.')
    } finally {
      setIsAdminSubmitting(false)
    }
  }

  // Pending invitations calculation
  const pendingCount = isFixture
    ? (data.invitations ? data.invitations.filter((i) => i.status === 'pending').length : 0)
    : liveInvitations.filter((i) => i.status === 'pending').length

  const hasMultipleAdults =
    data.members.filter((m) => m.role === 'member' || m.role === 'administrator').length > 1

  // Genuine attention items (only real issues, do not manufacture urgency)
  const attentionItems: Array<{ id: string; message: string; actionText?: string; onAction?: () => void }> = []
  if (!data.household.timezone || data.household.timezone === 'UTC') {
    attentionItems.push({
      id: 'tz-check',
      message: 'Household is currently set to UTC. Verify your local time zone for accurate daily scheduling.',
    })
  }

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
      {/* A. Page Heading with Context and Primary Action */}
      <header className="page-header admin-overview-header">
        <div className="admin-overview-header-copy">
          <h1 className="page-title">Household overview</h1>
          <p className="page-subtitle">
            Manage membership and review coordinated daily setup for{' '}
            <strong className="admin-overview-hh-name">{data.household.name}</strong>.
          </p>
        </div>
        <div className="admin-overview-primary-action">
          <button
            ref={inviteButtonRef}
            type="button"
            className="submit-btn primary-invite-btn"
            onClick={handleOpenInviteModal}
          >
            <svg width="16" height="16" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" style={{ marginRight: '0.375rem' }}>
              <path d="M8 9a3 3 0 100-6 3 3 0 000 6zM8 11a6 6 0 016 6H2a6 6 0 016-6zM16 7a1 1 0 10-2 0v1h-1a1 1 0 100 2h1v1a1 1 0 102 0v-1h1a1 1 0 100-2h-1V7z" />
            </svg>
            Invite an adult
          </button>
        </div>
      </header>

      {/* Global In-Page Confirmation Banner */}
      {pageNotification && (
        <div
          role="status"
          aria-live="polite"
          className={`status-banner ${pageNotification.type === 'success' ? 'status-banner-success' : 'status-banner-error'}`}
          style={{ marginBottom: '1.25rem' }}
        >
          <span>{pageNotification.message}</span>
        </div>
      )}

      {/* B. Attention Area (Only shown when genuine actionable items exist) */}
      {attentionItems.length > 0 && (
        <section
          className="dashboard-card attention-card"
          aria-labelledby="attention-heading"
          role="region"
        >
          <div className="card-header-row" style={{ marginBottom: '0.75rem' }}>
            <h2 id="attention-heading" className="card-heading" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: '#92400e' }}>
              <svg width="18" height="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                <path fillRule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clipRule="evenodd" />
              </svg>
              Attention needed
            </h2>
          </div>
          <ul className="attention-list">
            {attentionItems.map((item) => (
              <li key={item.id} className="attention-item">
                <span>{item.message}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* Typed Assistant Testing Interface (Phase 2C.3) */}
      <TypedAssistantSection
        householdId={data.household.id}
        householdTimezone={data.household.timezone}
        householdName={data.household.name}
      />

      <div className="dashboard-grid">
        {/* C. Setup Guidance (Collapsible, verified conditions, single-adult valid) */}
        {!checklistDismissed && (
          <section
            className="dashboard-card checklist-card"
            aria-labelledby="checklist-heading"
          >
            <div className="card-header-row">
              <h2 id="checklist-heading" className="card-heading">
                Setup checklist
              </h2>
              <button
                type="button"
                className="checklist-toggle-btn"
                onClick={() => setChecklistDismissed(true)}
                aria-label="Hide setup checklist"
              >
                Dismiss
              </button>
            </div>
            <p className="checklist-subtext">
              Verifiable household milestones. Single-adult households are fully complete and valid for everyday use.
            </p>
            <div className="checklist-container">
              <div className="checklist-item">
                <span className="checklist-check" aria-hidden="true">✓</span>
                <span className="checklist-text-done">
                  Household established (<span className="checklist-val">{data.household.name}</span>)
                </span>
              </div>
              <div className="checklist-item">
                <span className="checklist-check" aria-hidden="true">✓</span>
                <span className="checklist-text-done">
                  Time zone configured (<span className="checklist-val">{data.household.timezone}</span>)
                </span>
              </div>
              <div className="checklist-item">
                {hasMultipleAdults ? (
                  <>
                    <span className="checklist-check" aria-hidden="true">✓</span>
                    <span className="checklist-text-done">
                      Collaborative adult member joined
                    </span>
                  </>
                ) : (
                  <>
                    <span className="checklist-optional" aria-hidden="true">○</span>
                    <span className="checklist-text-optional">
                      <strong>Optional:</strong> Invite another adult to collaborate on daily plans and clean journeys.
                    </span>
                  </>
                )}
              </div>
            </div>
          </section>
        )}

        {/* D. Adult Member Summary & In-Place Governance */}
        <section className="dashboard-card" aria-labelledby="members-heading">
          <div className="card-header-row">
            <div>
              <h2 id="members-heading" className="card-heading">
                Household members ({data.members.length})
              </h2>
              <p className="section-description">
                Active adult members with authenticated access to this household.
              </p>
            </div>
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
                      <span className="you-badge" aria-label="Current user">You</span>
                    )}
                  </div>
                </div>
                <div className="member-actions-cell">
                  <span
                    className={`member-role-badge ${
                      member.role === 'administrator' ? 'member-role-admin' : ''
                    }`}
                  >
                    {member.role === 'administrator' ? 'Administrator' : 'Member'}
                  </span>

                  {!isFixture && !member.isCurrentUser && (
                    <div className="member-admin-controls" role="group" aria-label={`Manage ${member.displayName}`}>
                      {member.role === 'member' ? (
                        <button
                          type="button"
                          className="inline-action-btn"
                          aria-label={`Promote ${member.displayName} to administrator`}
                          onClick={(e) => {
                            lastActionMemberButtonRef.current = e.currentTarget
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
                          aria-label={`Demote ${member.displayName} to member`}
                          onClick={(e) => {
                            lastActionMemberButtonRef.current = e.currentTarget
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
                        className="inline-action-btn inline-action-danger"
                        aria-label={`Remove ${member.displayName} from household`}
                        onClick={(e) => {
                          lastActionMemberButtonRef.current = e.currentTarget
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

          <footer className="card-privacy-notice">
            <svg width="14" height="14" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
              <path fillRule="evenodd" d="M10 1.944A11.954 11.954 0 012.166 5C2.056 5.649 2 6.319 2 7c0 5.225 3.34 9.67 8 11.317C14.66 16.67 18 12.225 18 7c0-.682-.057-1.35-.166-2.001A11.954 11.954 0 0110 1.944zM11 14a1 1 0 11-2 0 1 1 0 012 0zm0-7a1 1 0 10-2 0v3a1 1 0 102 0V7z" clipRule="evenodd" />
            </svg>
            <span>
              Each adult retains full control of their private login credentials. Administrators manage household access only; personal email addresses remain confidential.
            </span>
          </footer>
        </section>

        {/* E. Outstanding Invitations Summary */}
        <section className="dashboard-card" aria-labelledby="invitations-heading">
          <div className="card-header-row">
            <div>
              <h2 id="invitations-heading" className="card-heading">
                Pending invitations ({pendingCount})
              </h2>
              <p className="section-description">
                Active invitation codes awaiting adult member acceptance.
              </p>
            </div>
            <button
              type="button"
              className="card-action-btn"
              onClick={handleOpenInviteModal}
            >
              + Create invitation
            </button>
          </div>

          {revokeError && (
            <div className="status-banner status-banner-error" style={{ marginBottom: '0.75rem' }}>
              <span>{revokeError}</span>
            </div>
          )}

          {/* Distinct states: Loading, Error, Empty, List */}
          {isLoadingInvitations && !isFixture ? (
            <div className="invitations-loading-state" role="status">
              <span className="loading-spinner" aria-hidden="true" />
              <span>Loading pending invitations...</span>
            </div>
          ) : invitationsLoadError && !isFixture ? (
            <div className="status-banner status-banner-error">
              <span>{invitationsLoadError}</span>
              <button
                type="button"
                className="inline-action-btn"
                style={{ marginLeft: '0.75rem', textDecoration: 'underline' }}
                onClick={fetchInvitations}
              >
                Retry
              </button>
            </div>
          ) : isFixture && data.invitations && data.invitations.length > 0 ? (
            <div className="members-list" role="list">
              {data.invitations.map((inv) => (
                <div key={inv.id} className="invitation-row" role="listitem">
                  <div className="invitation-meta">
                    <span className="invitation-label">{inv.label}</span>
                    <span className="invitation-expiry">
                      Expires: {inv.expiresAt}
                    </span>
                  </div>
                  <span className="invitation-status-badge">Pending acceptance</span>
                </div>
              ))}
            </div>
          ) : !isFixture && liveInvitations.length > 0 ? (
            <div className="members-list" role="list">
              {liveInvitations.map((inv) => {
                const isPending = inv.status === 'pending'
                const formattedExpiry = new Date(inv.expires_at).toLocaleDateString(undefined, {
                  year: 'numeric',
                  month: 'short',
                  day: 'numeric',
                })
                const formattedCreated = new Date(inv.created_at).toLocaleDateString(undefined, {
                  year: 'numeric',
                  month: 'short',
                  day: 'numeric',
                })

                return (
                  <div key={inv.id} className="invitation-row" role="listitem">
                    <div className="invitation-meta">
                      <span className="invitation-label">
                        Invitation #{inv.id.slice(0, 8)} (Member role)
                      </span>
                      <span className="invitation-expiry">
                        Issued {formattedCreated} · Expires: {formattedExpiry}
                      </span>
                    </div>
                    <div className="invitation-action-group">
                      <span
                        className={`invitation-status-badge ${
                          isPending
                            ? 'invitation-badge-pending'
                            : inv.status === 'accepted'
                            ? 'invitation-badge-accepted'
                            : 'invitation-badge-inactive'
                        }`}
                      >
                        {isPending
                          ? 'Pending acceptance'
                          : inv.status === 'accepted'
                          ? 'Accepted'
                          : inv.status === 'expired'
                          ? 'Expired'
                          : 'Revoked'}
                      </span>
                      {isPending && (
                        <button
                          type="button"
                          className="inline-action-btn inline-action-danger"
                          disabled={isRevokingId === inv.id}
                          aria-label={`Revoke invitation issued on ${formattedCreated}`}
                          onClick={() => handleRevokeInvite(inv.id)}
                        >
                          {isRevokingId === inv.id ? 'Revoking...' : 'Revoke'}
                        </button>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="empty-invitations-box">
              <p className="empty-text">
                No active invitations. Click <strong>Invite an adult</strong> to generate a secure, single-use joining token.
              </p>
            </div>
          )}
        </section>

        {/* Managed Child Profiles (Phase 1C.3 Governance) */}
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

        {/* F. Upcoming Feature Areas (Secondary & Informational) */}
        <section className="dashboard-card upcoming-features-card" aria-labelledby="features-heading">
          <h2 id="features-heading" className="card-heading" style={{ marginBottom: '0.5rem' }}>
            Upcoming capabilities
          </h2>
          <p className="upcoming-subtext">
            Coordinated family tools connecting to your household space in future updates:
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

      {/* Accessible Invitation Generation Modal */}
      {inviteModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="invite-modal-title"
          className="admin-modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget && !isGeneratingInvite) handleCloseInviteModal()
          }}
        >
          <div className="admin-modal-panel">
            <h2 id="invite-modal-title" className="admin-modal-title">
              Invite an adult member
            </h2>

            {isFixture ? (
              <>
                <p className="admin-modal-description">
                  Synthetic preview mode. In live mode, this generates a secure token for an adult to join {data.household.name}.
                </p>
                <div className="modal-actions-row">
                  <button
                    type="button"
                    className="submit-btn"
                    style={{ width: 'auto' }}
                    onClick={handleCloseInviteModal}
                  >
                    Close
                  </button>
                </div>
              </>
            ) : !generatedToken ? (
              <>
                <p className="admin-modal-description">
                  Generate a secure single-use invitation token. Share it directly with the adult you want to invite into <strong>{data.household.name}</strong>.
                </p>

                <div className="privacy-callout">
                  <strong>Privacy notice:</strong> BreatheWise does not send emails. You must copy and share this token privately.
                </div>

                {inviteError && (
                  <div className="status-banner status-banner-error" style={{ marginBottom: '1rem' }}>
                    <span>{inviteError}</span>
                  </div>
                )}

                <div className="modal-actions-row">
                  <button
                    type="button"
                    className="inline-action-btn"
                    onClick={handleCloseInviteModal}
                    disabled={isGeneratingInvite}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="submit-btn"
                    style={{ width: 'auto', padding: '0.5rem 1.25rem' }}
                    onClick={handleGenerateInvite}
                    disabled={isGeneratingInvite}
                  >
                    {isGeneratingInvite ? 'Generating...' : 'Create Invitation'}
                  </button>
                </div>
              </>
            ) : (
              <>
                <p className="admin-modal-description">
                  Share this invitation token with the adult you are inviting. It expires in 7 days and can only be redeemed once.
                </p>

                <div
                  className="token-display-box"
                  role="region"
                  aria-label="Invitation token"
                >
                  <span className="token-code">{generatedToken}</span>
                </div>

                {clipboardError && (
                  <div className="status-banner status-banner-error" style={{ marginBottom: '1rem' }}>
                    <span>{clipboardError}</span>
                  </div>
                )}

                <p className="token-retrieval-warning">
                  Closing this window will permanently dismiss the plain token. Ensure you have copied it before clicking Done.
                </p>

                <div className="modal-actions-row">
                  <button
                    type="button"
                    className="card-action-btn copy-token-btn"
                    onClick={handleCopyToken}
                  >
                    {copiedToken ? '✓ Copied to clipboard' : 'Copy token'}
                  </button>
                  <button
                    type="button"
                    className="submit-btn"
                    style={{ width: 'auto', padding: '0.5rem 1.25rem' }}
                    onClick={handleCloseInviteModal}
                  >
                    Done
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Member Administration (Promote/Demote/Remove) Reauthentication Confirmation Modal */}
      {adminTargetUser && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="member-admin-title"
          className="admin-modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget && !isAdminSubmitting) setAdminTargetUser(null)
          }}
        >
          <div className="admin-modal-panel">
            <h2 id="member-admin-title" className="admin-modal-title">
              {adminTargetUser.action === 'remove'
                ? `Remove ${adminTargetUser.displayName}?`
                : adminTargetUser.action === 'promote'
                ? `Promote ${adminTargetUser.displayName} to Administrator?`
                : `Demote ${adminTargetUser.displayName} to Member?`}
            </h2>

            <p className="admin-modal-description">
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

            <div className="modal-actions-row">
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => {
                  setAdminTargetUser(null)
                  lastActionMemberButtonRef.current?.focus()
                }}
                disabled={isAdminSubmitting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="submit-btn"
                style={{
                  width: 'auto',
                  padding: '0.5rem 1.25rem',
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
