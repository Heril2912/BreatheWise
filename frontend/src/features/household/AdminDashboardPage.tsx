import { useState, useRef, useEffect } from 'react'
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
  invitations: Array<{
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

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/)
  if (parts.length >= 2) {
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
  }
  return name.slice(0, 2).toUpperCase()
}

export function AdminDashboardPage({
  onNavigate,
  data = DEFAULT_FIXTURE_DATA,
  isFixture = false,
}: AdminDashboardPageProps) {
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [inviteModalOpen, setInviteModalOpen] = useState(false)
  const accountMenuRef = useRef<HTMLDivElement>(null)

  // Close account dropdown on click outside or Escape
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setAccountMenuOpen(false)
        setInviteModalOpen(false)
      }
    }
    const handleClickOutside = (e: MouseEvent) => {
      if (accountMenuRef.current && !accountMenuRef.current.contains(e.target as Node)) {
        setAccountMenuOpen(false)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    document.addEventListener('mousedown', handleClickOutside)
    return () => {
      window.removeEventListener('keydown', handleKeyDown)
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [])

  const hasMultipleAdults = data.members.filter((m) => m.role === 'member' || m.role === 'administrator').length > 1

  return (
    <div className="admin-layout">
      {/* Skip to Content for Accessibility */}
      <a href="#admin-main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Sidebar Navigation */}
      <aside className="admin-sidebar" aria-label="Household Workspace Navigation">
        <a href="#dashboard" className="sidebar-brand" onClick={(e) => e.preventDefault()}>
          <svg
            className="sidebar-icon"
            viewBox="0 0 28 28"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            aria-hidden="true"
          >
            <path
              d="M14 3C8.5 7 5 12.5 5 17.5C5 22.5 9 26 14 26C19 26 23 22.5 23 17.5C23 12.5 19.5 7 14 3Z"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <path
              d="M14 9V23M14 14C11.5 13 8.5 14 8.5 14M14 18C16.5 17 19.5 18 19.5 18"
              stroke="currentColor"
              strokeWidth="1.75"
              strokeLinecap="round"
            />
          </svg>
          <span className="sidebar-wordmark">BreatheWise</span>
        </a>

        <nav className="sidebar-nav">
          <button type="button" className="nav-link active" aria-current="page">
            <span>Household overview</span>
          </button>
        </nav>

        <footer className="sidebar-footer">
          <span>Household Administrator workspace.</span>
        </footer>
      </aside>

      {/* Main Workspace Area */}
      <div className="admin-main">
        {/* Top Header Bar */}
        <header className="admin-topbar">
          <div className="topbar-household-badge">
            <span className="household-pill">Household</span>
            <span className="household-name-display">{data.household.name}</span>
          </div>

          {/* Account Menu */}
          <div className="topbar-account-menu" ref={accountMenuRef}>
            <button
              type="button"
              className="account-menu-trigger"
              onClick={() => setAccountMenuOpen((prev) => !prev)}
              aria-expanded={accountMenuOpen}
              aria-haspopup="true"
              aria-label="Account options for administrator"
            >
              <span className="account-avatar-initials" aria-hidden="true">
                {getInitials(data.currentUser.displayName)}
              </span>
              <span>{data.currentUser.displayName}</span>
              <span style={{ fontSize: '0.625rem', color: 'var(--color-ink-muted)' }} aria-hidden="true">▼</span>
            </button>

            {accountMenuOpen && (
              <div className="account-dropdown" role="menu">
                <div className="dropdown-user-info">
                  <div className="dropdown-user-name">{data.currentUser.displayName}</div>
                  <div className="dropdown-user-role">Household Administrator</div>
                </div>
                <button
                  type="button"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => {
                    setAccountMenuOpen(false)
                    onNavigate('/login')
                  }}
                >
                  Sign out
                </button>
              </div>
            )}
          </div>
        </header>

        {/* Page Content */}
        <main id="admin-main-content" className="admin-content">
          {isFixture && (
            <div
              style={{
                padding: '0.625rem 0.875rem',
                backgroundColor: 'var(--color-warm-muted)',
                border: '1px solid var(--color-warm-border)',
                borderRadius: '6px',
                fontSize: '0.8125rem',
                color: 'var(--color-ink-secondary)',
                marginBottom: '1.5rem',
              }}
              role="status"
            >
              <strong>Development inspection:</strong> Viewing the household administrator dashboard with synthetic fixture data. Excluded from production builds.
            </div>
          )}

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
                  Pending invitations ({data.invitations.length})
                </h2>
              </div>

              {data.invitations.length > 0 ? (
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
                <p style={{ margin: 0, fontSize: '0.875rem', color: 'var(--color-ink-muted)' }}>
                  No pending invitations.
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
        </main>
      </div>

      {/* Accessible Invitation Dialog (Notice when backend is not connected) */}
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
            <p style={{ margin: '0 0 1.25rem 0', fontSize: '0.875rem', color: 'var(--color-ink-secondary)' }}>
              Invitation generation and delivery will be available when member invitation services are connected in Phase 1B/1C.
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
    </div>
  )
}
