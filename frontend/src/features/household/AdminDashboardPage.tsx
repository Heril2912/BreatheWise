import { useState } from 'react'
import { HouseholdShell } from './HouseholdShell'
import { getInitials } from '../../shared/formatters'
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
  isFixture = false,
}: AdminDashboardPageProps) {
  const [inviteModalOpen, setInviteModalOpen] = useState(false)

  const hasMultipleAdults =
    data.members.filter((m) => m.role === 'member' || m.role === 'administrator').length > 1

  return (
    <HouseholdShell
      household={data.household}
      availableHouseholds={availableHouseholds}
      onSelectHousehold={onSelectHousehold}
      currentUser={data.currentUser}
      onNavigate={onNavigate}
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
              onClick={() => setInviteModalOpen(true)}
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

          <div style={{ marginTop: '0.875rem', fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
            Each adult controls their private profile and credentials. Administrators manage household access only.
          </div>
        </section>

        {/* 3. Pending Invitations */}
        <section className="dashboard-card" aria-labelledby="invitations-heading">
          <div className="card-header-row">
            <h2 id="invitations-heading" className="card-heading">
              Pending invitations ({data.invitations ? data.invitations.length : 0})
            </h2>
          </div>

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
          ) : (
            <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--color-ink-muted)', lineHeight: 1.5 }}>
              Invitation generation and delivery services will connect in Phase 1C.2.
            </p>
          )}
        </section>

        {/* 4. Upcoming Domain Feature Areas (Secondary & Informational) */}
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

      {/* Accessible Invitation Dialog */}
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
            if (e.target === e.currentTarget) setInviteModalOpen(false)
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
            <p style={{ margin: '0 0 1.25rem 0', fontSize: '0.875rem', color: 'var(--color-ink-secondary)', lineHeight: 1.5 }}>
              Invitation generation and delivery services connect in Phase 1C.2.
            </p>

            <button
              type="button"
              className="submit-btn"
              onClick={() => setInviteModalOpen(false)}
            >
              Close
            </button>
          </div>
        </div>
      )}
    </HouseholdShell>
  )
}
