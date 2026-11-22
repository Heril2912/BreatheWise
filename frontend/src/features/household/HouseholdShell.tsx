import { useState, useRef, useEffect, type ReactNode } from 'react'
import { getInitials } from '../../shared/formatters'
import { logoutUser } from '../../api/auth'
import { leaveHousehold, type MemberDirectoryEntry } from '../../api/households'
import { AccountSecurityModal } from '../auth/AccountSecurityModal'
import { HouseholdPrivacyModal } from './HouseholdPrivacyModal'
import './AdminDashboardPage.css'

export interface SharedHouseholdContext {
  id: string
  name: string
  timezone: string
}

export interface SharedUserContext {
  id: string
  displayName: string
  role: 'administrator' | 'member'
}

interface HouseholdShellProps {
  household?: SharedHouseholdContext
  availableHouseholds?: SharedHouseholdContext[]
  onSelectHousehold?: (householdId: string) => void
  currentUser: SharedUserContext
  members?: MemberDirectoryEntry[]
  onNavigate: (route: string) => void
  onHouseholdLeaveSuccess?: () => void
  activeNav?: 'overview'
  isFixture?: boolean
  fixtureNoticeText?: string
  children: ReactNode
}

export function HouseholdShell({
  household = { id: 'default', name: 'My Household', timezone: 'UTC' },
  availableHouseholds = [],
  onSelectHousehold,
  currentUser,
  members = [],
  onNavigate,
  onHouseholdLeaveSuccess,
  isFixture = false,
  fixtureNoticeText = 'Development inspection: Viewing with synthetic fixture data. Excluded from production builds.',
  children,
}: HouseholdShellProps) {
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [householdMenuOpen, setHouseholdMenuOpen] = useState(false)
  const [securityModalOpen, setSecurityModalOpen] = useState(false)
  const [privacyModalOpen, setPrivacyModalOpen] = useState(false)
  const [leaveModalOpen, setLeaveModalOpen] = useState(false)
  const [leaveError, setLeaveError] = useState<string | null>(null)
  const [isLeaving, setIsLeaving] = useState(false)
  const accountMenuRef = useRef<HTMLDivElement>(null)
  const householdMenuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setAccountMenuOpen(false)
        setHouseholdMenuOpen(false)
        setSecurityModalOpen(false)
      }
    }
    const handleClickOutside = (e: MouseEvent) => {
      if (accountMenuRef.current && !accountMenuRef.current.contains(e.target as Node)) {
        setAccountMenuOpen(false)
      }
      if (householdMenuRef.current && !householdMenuRef.current.contains(e.target as Node)) {
        setHouseholdMenuOpen(false)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    document.addEventListener('mousedown', handleClickOutside)
    return () => {
      window.removeEventListener('keydown', handleKeyDown)
      document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [])

  const handleSignOut = async () => {
    setAccountMenuOpen(false)
    try {
      await logoutUser()
    } catch {
      // Proceed with navigation even if server fails
    }
    onNavigate('/login')
  }

  const roleDisplay = currentUser.role === 'administrator' ? 'Household Administrator' : 'Adult Member'
  const hasMultipleHouseholds = availableHouseholds.length > 1

  return (
    <div className="admin-layout">
      {/* Skip to Content for Accessibility */}
      <a href="#household-main-content" className="skip-link">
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
            <span>{currentUser.role === 'administrator' ? 'Household overview' : 'Your household'}</span>
          </button>
        </nav>

        <footer className="sidebar-footer">
          <span>{roleDisplay} workspace.</span>
        </footer>
      </aside>

      {/* Main Workspace Area */}
      <div className="admin-main">
        {/* Top Header Bar */}
        <header className="admin-topbar">
          {/* Household Context / Selector */}
          <div className="topbar-household-badge" ref={householdMenuRef} style={{ position: 'relative' }}>
            <span className="household-pill">Household</span>
            {hasMultipleHouseholds ? (
              <button
                type="button"
                className="household-name-display"
                onClick={() => setHouseholdMenuOpen((prev) => !prev)}
                aria-expanded={householdMenuOpen}
                aria-haspopup="true"
                style={{
                  background: 'none',
                  border: 'none',
                  cursor: 'pointer',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '0.375rem',
                  font: 'inherit',
                  padding: 0,
                }}
              >
                <span>{household.name}</span>
                <span style={{ fontSize: '0.625rem', color: 'var(--color-ink-muted)' }}>▼</span>
              </button>
            ) : (
              <span className="household-name-display">{household.name}</span>
            )}

            {householdMenuOpen && hasMultipleHouseholds && (
              <div
                className="account-dropdown"
                role="menu"
                style={{ top: '100%', left: 0, marginTop: '0.5rem', minWidth: '200px' }}
              >
                <div className="dropdown-user-info">
                  <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--color-ink-muted)' }}>
                    Switch Household
                  </div>
                </div>
                {availableHouseholds.map((h) => (
                  <button
                    key={h.id}
                    type="button"
                    className="dropdown-item"
                    role="menuitem"
                    onClick={() => {
                      setHouseholdMenuOpen(false)
                      if (onSelectHousehold) onSelectHousehold(h.id)
                    }}
                    style={{
                      fontWeight: h.id === household.id ? 600 : 400,
                      color: h.id === household.id ? 'var(--color-primary)' : 'inherit',
                    }}
                  >
                    {h.name}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Account Menu */}
          <div className="topbar-account-menu" ref={accountMenuRef}>
            <button
              type="button"
              className="account-menu-trigger"
              onClick={() => setAccountMenuOpen((prev) => !prev)}
              aria-expanded={accountMenuOpen}
              aria-haspopup="true"
              aria-label={`Account options for ${currentUser.displayName}`}
            >
              <span className="account-avatar-initials" aria-hidden="true">
                {getInitials(currentUser.displayName)}
              </span>
              <span>{currentUser.displayName}</span>
              <span style={{ fontSize: '0.625rem', color: 'var(--color-ink-muted)' }} aria-hidden="true">▼</span>
            </button>

            {accountMenuOpen && (
              <div className="account-dropdown" role="menu">
                <div className="dropdown-user-info">
                  <div className="dropdown-user-name">{currentUser.displayName}</div>
                  <div className="dropdown-user-role">{roleDisplay}</div>
                </div>
                <button
                  type="button"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => {
                    setAccountMenuOpen(false)
                    setSecurityModalOpen(true)
                  }}
                >
                  Account security
                </button>
                <button
                  type="button"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => {
                    setAccountMenuOpen(false)
                    setPrivacyModalOpen(true)
                  }}
                >
                  Household privacy
                </button>
                <button
                  type="button"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => {
                    setAccountMenuOpen(false)
                    setLeaveError(null)
                    setLeaveModalOpen(true)
                  }}
                  style={{ color: '#b91c1c' }}
                >
                  Leave household
                </button>
                <button
                  type="button"
                  className="dropdown-item"
                  role="menuitem"
                  onClick={handleSignOut}
                >
                  Sign out
                </button>
              </div>
            )}
          </div>
        </header>

        {/* Page Content */}
        <main id="household-main-content" className="admin-content">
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
              <strong>Development inspection:</strong> {fixtureNoticeText}
            </div>
          )}

          {children}
        </main>
      </div>

      <AccountSecurityModal
        isOpen={securityModalOpen}
        onClose={() => setSecurityModalOpen(false)}
        onSignOutAllComplete={() => {
          setSecurityModalOpen(false)
          onNavigate('/login')
        }}
      />

      <HouseholdPrivacyModal
        isOpen={privacyModalOpen}
        onClose={() => setPrivacyModalOpen(false)}
        householdId={household.id}
        householdName={household.name}
        members={members}
      />

      {/* Leave Household Confirmation Modal */}
      {leaveModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="leave-modal-title"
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
            if (e.target === e.currentTarget && !isLeaving) setLeaveModalOpen(false)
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
              id="leave-modal-title"
              style={{
                margin: '0 0 0.5rem 0',
                fontSize: '1.25rem',
                color: 'var(--color-ink-primary)',
              }}
            >
              Leave {household.name}?
            </h2>
            <p
              style={{
                margin: '0 0 1rem 0',
                fontSize: '0.875rem',
                color: 'var(--color-ink-secondary)',
                lineHeight: 1.5,
              }}
            >
              You will forfeit access to this household’s plans, member directory, and shared
              activities. Your account and personal credentials remain intact.
            </p>

            {leaveError && (
              <div
                className="status-banner status-banner-error"
                role="alert"
                style={{ marginBottom: '1rem' }}
              >
                <span>{leaveError}</span>
              </div>
            )}

            <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => setLeaveModalOpen(false)}
                disabled={isLeaving}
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
                  padding: '0.5rem 1rem',
                }}
                disabled={isLeaving}
                onClick={async () => {
                  setIsLeaving(true)
                  setLeaveError(null)
                  try {
                    await leaveHousehold(household.id)
                    setLeaveModalOpen(false)
                    if (onHouseholdLeaveSuccess) {
                      onHouseholdLeaveSuccess()
                    } else {
                      onNavigate('/onboarding/household')
                    }
                  } catch (err: unknown) {
                    setLeaveError(
                      err instanceof Error ? err.message : 'Unable to leave household.'
                    )
                  } finally {
                    setIsLeaving(false)
                  }
                }}
              >
                {isLeaving ? 'Leaving...' : 'Confirm Leave'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
