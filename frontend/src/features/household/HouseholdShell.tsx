import { useState, useRef, useEffect, type ReactNode } from 'react'
import { getInitials } from '../../shared/formatters'
import { logoutUser } from '../../api/auth'
import { AccountSecurityModal } from '../auth/AccountSecurityModal'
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
  currentUser: SharedUserContext
  onNavigate: (route: string) => void
  activeNav?: 'overview'
  isFixture?: boolean
  fixtureNoticeText?: string
  children: ReactNode
}

export function HouseholdShell({
  household = { id: 'default', name: 'My Household', timezone: 'UTC' },
  currentUser,
  onNavigate,
  isFixture = false,
  fixtureNoticeText = 'Development inspection: Viewing with synthetic fixture data. Excluded from production builds.',
  children,
}: HouseholdShellProps) {
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [securityModalOpen, setSecurityModalOpen] = useState(false)
  const accountMenuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setAccountMenuOpen(false)
        setSecurityModalOpen(false)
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
          <div className="topbar-household-badge">
            <span className="household-pill">Household</span>
            <span className="household-name-display">{household.name}</span>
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
    </div>
  )
}
