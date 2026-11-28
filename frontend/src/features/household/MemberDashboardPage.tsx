import { useState, useEffect, useCallback, useRef } from 'react'
import { HouseholdShell } from './HouseholdShell'
import { getInitials } from '../../shared/formatters'
import { ManagedProfilesSection } from './ManagedProfilesSection'
import { HouseholdPrivacyModal } from './HouseholdPrivacyModal'
import { AccountSecurityModal } from '../auth/AccountSecurityModal'
import {
  getMyPendingGuardianInvitations,
  respondToGuardianInvitation,
  type GuardianInvitationReviewResponse,
} from '../../api/households'
import { ApiError } from '../../api/client'
import './AdminDashboardPage.css'

export interface HouseholdMemberViewModel {
  household: {
    id: string
    name: string
    timezone: string
    createdAt: string
  }
  currentUser: {
    id: string
    displayName: string
    role: 'member'
  }
  members: Array<{
    id: string
    displayName: string
    role: 'administrator' | 'member'
    isCurrentUser: boolean
    status: 'active'
  }>
}

interface MemberDashboardPageProps {
  onNavigate: (route: string) => void
  data?: HouseholdMemberViewModel
  availableHouseholds?: Array<{ id: string; name: string; timezone: string }>
  onSelectHousehold?: (householdId: string) => void
  onHouseholdLeaveSuccess?: () => void
  onSignOut?: () => void
  isFixture?: boolean
}

// Synthetic default fixture data for ordinary adult member
const DEFAULT_MEMBER_FIXTURE: HouseholdMemberViewModel = {
  household: {
    id: 'hh-sharma-123',
    name: 'Sharma Residence',
    timezone: 'Asia/Kolkata',
    createdAt: '2026-11-20',
  },
  currentUser: {
    id: 'usr-2',
    displayName: 'Rajesh Sharma',
    role: 'member',
  },
  members: [
    {
      id: 'usr-1',
      displayName: 'Priya Sharma',
      role: 'administrator',
      isCurrentUser: false,
      status: 'active',
    },
    {
      id: 'usr-2',
      displayName: 'Rajesh Sharma',
      role: 'member',
      isCurrentUser: true,
      status: 'active',
    },
  ],
}

export function MemberDashboardPage({
  onNavigate,
  data = DEFAULT_MEMBER_FIXTURE,
  availableHouseholds = [],
  onSelectHousehold,
  onHouseholdLeaveSuccess,
  onSignOut,
  isFixture = false,
}: MemberDashboardPageProps) {
  // Guardian invitations state
  const [pendingGuardianInvs, setPendingGuardianInvs] = useState<
    GuardianInvitationReviewResponse[]
  >([])
  const [isLoadingGuardianInvs, setIsLoadingGuardianInvs] = useState(false)
  const [guardianInvsError, setGuardianInvsError] = useState<string | null>(null)
  const [respondingInvId, setRespondingInvId] = useState<string | null>(null)
  const [guardianActionFeedback, setGuardianActionFeedback] = useState<string | null>(null)

  // Direct modal controls for quick actions
  const [privacyModalOpen, setPrivacyModalOpen] = useState(false)
  const [securityModalOpen, setSecurityModalOpen] = useState(false)

  // Section anchor scroll helper
  const scrollToSection = (sectionId: string) => {
    const el = document.getElementById(sectionId)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' })
      el.focus({ preventScroll: true })
    }
  }

  // Ref for focus restoration after modal
  const lastModalTriggerRef = useRef<HTMLButtonElement | null>(null)

  // Request generation ref for race isolation
  const guardianReqGen = useRef(0)
  const abortControllerRef = useRef<AbortController | null>(null)

  const fetchGuardianInvitations = useCallback(async () => {
    if (isFixture) return
    if (abortControllerRef.current) {
      abortControllerRef.current.abort()
    }
    const controller = new AbortController()
    abortControllerRef.current = controller
    const currentGen = ++guardianReqGen.current

    setIsLoadingGuardianInvs(true)
    setGuardianInvsError(null)
    try {
      const res = await getMyPendingGuardianInvitations(data.household.id, controller.signal)
      if (currentGen === guardianReqGen.current) {
        setPendingGuardianInvs(res.invitations)
      }
    } catch (err: unknown) {
      if (err instanceof ApiError && err.isAborted) return
      if (currentGen === guardianReqGen.current) {
        setPendingGuardianInvs([])
        setGuardianInvsError(
          err instanceof Error ? err.message : 'Unable to check guardian invitations.'
        )
      }
    } finally {
      if (currentGen === guardianReqGen.current) {
        setIsLoadingGuardianInvs(false)
      }
    }
  }, [data.household.id, isFixture])

  useEffect(() => {
    let ignore = false
    if (!isFixture) {
      const controller = new AbortController()
      abortControllerRef.current = controller
      const currentGen = ++guardianReqGen.current

      getMyPendingGuardianInvitations(data.household.id, controller.signal)
        .then((res) => {
          if (!ignore && currentGen === guardianReqGen.current) {
            setPendingGuardianInvs(res.invitations)
            setIsLoadingGuardianInvs(false)
          }
        })
        .catch((err: unknown) => {
          if (err instanceof ApiError && err.isAborted) return
          if (!ignore && currentGen === guardianReqGen.current) {
            setPendingGuardianInvs([])
            setGuardianInvsError(
              err instanceof Error ? err.message : 'Unable to check guardian invitations.'
            )
            setIsLoadingGuardianInvs(false)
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

  const handleRespondGuardianInvitation = async (invitationId: string, accept: boolean) => {
    setRespondingInvId(invitationId)
    setGuardianInvsError(null)
    try {
      const res = await respondToGuardianInvitation(data.household.id, invitationId, accept)
      setGuardianActionFeedback(res.message || (accept ? 'Guardianship accepted.' : 'Invitation declined.'))
      await fetchGuardianInvitations()
      setTimeout(() => setGuardianActionFeedback(null), 4000)
    } catch (err: unknown) {
      setGuardianInvsError(
        err instanceof Error ? err.message : 'Action failed.'
      )
    } finally {
      setRespondingInvId(null)
    }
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
      activeNav="household"
      onHouseholdLeaveSuccess={onHouseholdLeaveSuccess}
      onSignOut={onSignOut}
      isFixture={isFixture}
      fixtureNoticeText="Viewing the adult member dashboard with synthetic fixture data. Excluded from production builds."
    >
      {/* A. Clean Household Header */}
      <header className="page-header" style={{ marginBottom: '1.25rem' }}>
        <h1 className="page-title" style={{ margin: 0 }}>Household</h1>
        <p className="page-subtitle" style={{ margin: '0.25rem 0 0', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
          Members, child profiles, and guardian invitations for{' '}
          <strong>{data.household.name}</strong>.
        </p>
      </header>

      {/* Global In-Page Status Notification */}
      {guardianActionFeedback && (
        <div
          role="status"
          aria-live="polite"
          className="status-banner status-banner-success"
          style={{ marginBottom: '1.25rem' }}
        >
          <span>{guardianActionFeedback}</span>
        </div>
      )}

      {/* C. Guardian Invitation Attention Area */}
      {isLoadingGuardianInvs && !isFixture ? (
        <div className="dashboard-card" style={{ padding: '1rem 1.5rem', marginBottom: '1.75rem' }}>
          <div className="invitations-loading-state" role="status">
            <span className="loading-spinner" aria-hidden="true" />
            <span>Checking guardian requests...</span>
          </div>
        </div>
      ) : guardianInvsError && !isFixture ? (
        <div className="dashboard-card" style={{ marginBottom: '1.75rem', borderColor: '#fca5a5' }}>
          <div className="status-banner status-banner-error" style={{ margin: 0 }}>
            <span>{guardianInvsError}</span>
            <button
              type="button"
              className="inline-action-btn"
              style={{ marginLeft: '0.75rem', textDecoration: 'underline' }}
              onClick={fetchGuardianInvitations}
            >
              Retry
            </button>
          </div>
        </div>
      ) : pendingGuardianInvs.length > 0 ? (
        <section
          className="dashboard-card"
          aria-labelledby="guardian-invites-heading"
          style={{
            backgroundColor: 'var(--bw-color-surface, #24262A)',
            borderColor: 'var(--bw-color-primary, #FFC928)',
            marginBottom: '1.75rem',
          }}
        >
          <div className="card-header-row" style={{ marginBottom: '0.75rem' }}>
            <h2 id="guardian-invites-heading" className="card-heading" style={{ color: 'var(--bw-color-primary, #FFC928)', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <svg width="18" height="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                <path d="M10 2a6 6 0 00-6 6v3.586l-.707.707A1 1 0 004 14h12a1 1 0 00.707-1.707L16 11.586V8a6 6 0 00-6-6zM10 18a3 3 0 01-3-3h6a3 3 0 01-3 3z" />
              </svg>
              Guardian invitations requiring your decision ({pendingGuardianInvs.length})
            </h2>
          </div>
          <p style={{ margin: '0 0 1rem 0', fontSize: '0.8125rem', color: 'var(--bw-color-text-muted, #B4B8B2)', lineHeight: 1.45 }}>
            Another guardian in {data.household.name} has proposed sharing care coordination for a child profile. Review and respond:
          </p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.625rem' }}>
            {pendingGuardianInvs.map((inv) => (
              <div
                key={inv.invitation_id}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  backgroundColor: 'var(--bw-color-surface-raised, #2C2F34)',
                  padding: '0.75rem 1rem',
                  borderRadius: '8px',
                  border: '1px solid var(--bw-color-border, #3A3D43)',
                }}
              >
                <div>
                  <div style={{ fontSize: '0.875rem', fontWeight: 600, color: 'var(--bw-color-text, #F2F4F1)' }}>
                    {inv.child_display_name}
                  </div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)', marginTop: '0.125rem' }}>
                    Proposed by: {inv.proposing_guardian_name} · Expires: {new Date(inv.expires_at).toLocaleDateString()}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem' }}>
                  <button
                    type="button"
                    className="card-action-btn"
                    style={{ fontSize: '0.75rem', padding: '0.3rem 0.75rem' }}
                    disabled={respondingInvId === inv.invitation_id}
                    onClick={() => handleRespondGuardianInvitation(inv.invitation_id, true)}
                  >
                    Accept guardianship
                  </button>
                  <button
                    type="button"
                    className="inline-action-btn"
                    style={{ fontSize: '0.75rem', color: '#FF8A8A' }}
                    disabled={respondingInvId === inv.invitation_id}
                    onClick={() => handleRespondGuardianInvitation(inv.invitation_id, false)}
                  >
                    Decline
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      <div className="dashboard-grid">
        {/* B. Relevant Member Actions Bar / Quick Navigation */}
        <section className="dashboard-card" aria-labelledby="member-actions-heading">
          <div className="card-header-row" style={{ marginBottom: '0.5rem' }}>
            <h2 id="member-actions-heading" className="card-heading">
              Your member controls
            </h2>
          </div>
          <p className="section-description" style={{ marginBottom: '1rem' }}>
            Direct access to your authorized household coordination destinations and personal privacy settings:
          </p>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
              gap: '0.875rem',
            }}
          >
            <button
              type="button"
              className="card-action-btn"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.625rem',
                padding: '0.75rem 1rem',
                textAlign: 'left',
              }}
              onClick={() => scrollToSection('managed-profiles-heading')}
            >
              <svg width="18" height="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" style={{ color: 'var(--bw-color-primary, #FFC928)' }}>
                <path d="M9 6a3 3 0 11-6 0 3 3 0 016 0zM17 6a3 3 0 11-6 0 3 3 0 016 0zM12.93 17c.046-.327.07-.66.07-1a6.97 6.97 0 00-1.5-4.33A5 5 0 0119 16v1h-6.07zM6 11a5 5 0 015 5v1H1v-1a5 5 0 015-5z" />
              </svg>
              <div>
                <strong style={{ display: 'block', fontSize: '0.875rem', color: 'var(--bw-color-text, #F2F4F1)' }}>
                  Managed profiles
                </strong>
                <span style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                  View children you manage
                </span>
              </div>
            </button>

            <button
              type="button"
              className="card-action-btn"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.625rem',
                padding: '0.75rem 1rem',
                textAlign: 'left',
              }}
              onClick={(e) => {
                lastModalTriggerRef.current = e.currentTarget
                setPrivacyModalOpen(true)
              }}
            >
              <svg width="18" height="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" style={{ color: 'var(--bw-color-primary, #FFC928)' }}>
                <path fillRule="evenodd" d="M10 1.944A11.954 11.954 0 012.166 5C2.056 5.649 2 6.319 2 7c0 5.225 3.34 9.67 8 11.317C14.66 16.67 18 12.225 18 7c0-.682-.057-1.35-.166-2.001A11.954 11.954 0 0110 1.944zM11 14a1 1 0 11-2 0 1 1 0 012 0zm0-7a1 1 0 10-2 0v3a1 1 0 102 0V7z" clipRule="evenodd" />
              </svg>
              <div>
                <strong style={{ display: 'block', fontSize: '0.875rem', color: 'var(--bw-color-text, #F2F4F1)' }}>
                  Household privacy
                </strong>
                <span style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                  Manage schedule sharing
                </span>
              </div>
            </button>

            <button
              type="button"
              className="card-action-btn"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.625rem',
                padding: '0.75rem 1rem',
                textAlign: 'left',
              }}
              onClick={(e) => {
                lastModalTriggerRef.current = e.currentTarget
                setSecurityModalOpen(true)
              }}
            >
              <svg width="18" height="18" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" style={{ color: 'var(--bw-color-primary, #FFC928)' }}>
                <path fillRule="evenodd" d="M5 9V7a5 5 0 0110 0v2a2 2 0 012 2v5a2 2 0 01-2 2H5a2 2 0 01-2-2v-5a2 2 0 012-2zm8-2v2H7V7a3 3 0 016 0z" clipRule="evenodd" />
              </svg>
              <div>
                <strong style={{ display: 'block', fontSize: '0.875rem', color: 'var(--bw-color-text, #F2F4F1)' }}>
                  Account & security
                </strong>
                <span style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)' }}>
                  Password and recovery codes
                </span>
              </div>
            </button>
          </div>
        </section>

        {/* E. Permitted Adult Household Directory */}
        <section className="dashboard-card" aria-labelledby="member-directory-heading">
          <div className="card-header-row">
            <div>
              <h2 id="member-directory-heading" className="card-heading">
                Household members ({data.members.length})
              </h2>
              <p className="section-description">
                Active adult members with authenticated access to {data.household.name}.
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
                <div>
                  <span
                    className={`member-role-badge ${
                      member.role === 'administrator' ? 'member-role-admin' : ''
                    }`}
                  >
                    {member.role === 'administrator' ? 'Administrator' : 'Member'}
                  </span>
                </div>
              </div>
            ))}
          </div>

          <footer className="card-privacy-notice">
            <svg width="14" height="14" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
              <path fillRule="evenodd" d="M10 1.944A11.954 11.954 0 012.166 5C2.056 5.649 2 6.319 2 7c0 5.225 3.34 9.67 8 11.317C14.66 16.67 18 12.225 18 7c0-.682-.057-1.35-.166-2.001A11.954 11.954 0 0110 1.944zM11 14a1 1 0 11-2 0 1 1 0 012 0zm0-7a1 1 0 10-2 0v3a1 1 0 102 0V7z" clipRule="evenodd" />
            </svg>
            <span>
              Only display names and active household roles are shared in the member directory. Private email addresses remain strictly confidential.
            </span>
          </footer>
        </section>

        {/* D. Authorized Managed Child Profiles (Phase 1C.3 Governance) */}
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
      </div>

      {/* Household Privacy Modal */}
      <HouseholdPrivacyModal
        isOpen={privacyModalOpen}
        onClose={() => {
          setPrivacyModalOpen(false)
          lastModalTriggerRef.current?.focus()
        }}
        householdId={data.household.id}
        householdName={data.household.name}
        members={data.members.map((m) => ({
          user_id: m.id,
          display_name: m.displayName,
          role: m.role,
          is_current_user: m.isCurrentUser,
        }))}
      />

      {/* Account Security Modal */}
      <AccountSecurityModal
        isOpen={securityModalOpen}
        onClose={() => {
          setSecurityModalOpen(false)
          lastModalTriggerRef.current?.focus()
        }}
        onSignOutAllComplete={() => {
          setSecurityModalOpen(false)
          onNavigate('/login')
        }}
      />
    </HouseholdShell>
  )
}
