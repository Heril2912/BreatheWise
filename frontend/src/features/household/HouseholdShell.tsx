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
  onOpenPrivacy?: () => void
  activeNav?:
    | 'overview'
    | 'activities'
    | 'conversation'
    | 'tools'
    | 'members'
    | 'profiles'
    | 'privacy'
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
  activeNav = 'overview',
  isFixture = false,
  fixtureNoticeText = 'Development inspection: Viewing with synthetic fixture data. Excluded from production builds.',
  children,
}: HouseholdShellProps) {
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false)
  const [accountMenuOpen, setAccountMenuOpen] = useState(false)
  const [householdMenuOpen, setHouseholdMenuOpen] = useState(false)
  const [securityModalOpen, setSecurityModalOpen] = useState(false)
  const [privacyModalOpen, setPrivacyModalOpen] = useState(false)
  const [leaveModalOpen, setLeaveModalOpen] = useState(false)
  const [leaveError, setLeaveError] = useState<string | null>(null)
  const [isLeaving, setIsLeaving] = useState(false)
  const [isSwitchingHousehold, setIsSwitchingHousehold] = useState(false)

  const accountMenuRef = useRef<HTMLDivElement>(null)
  const householdMenuRef = useRef<HTMLDivElement>(null)
  const drawerRef = useRef<HTMLDivElement>(null)
  const mobileToggleRef = useRef<HTMLButtonElement>(null)

  // Close menus and drawer on Esc or outside clicks
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (mobileDrawerOpen) {
          setMobileDrawerOpen(false)
          mobileToggleRef.current?.focus()
        }
        setAccountMenuOpen(false)
        setHouseholdMenuOpen(false)
        setSecurityModalOpen(false)
        setPrivacyModalOpen(false)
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
  }, [mobileDrawerOpen])

  // Prevent background scrolling when mobile drawer is open
  useEffect(() => {
    if (mobileDrawerOpen) {
      document.body.style.overflow = 'hidden'
      drawerRef.current?.focus()
    } else {
      document.body.style.overflow = ''
    }
    return () => {
      document.body.style.overflow = ''
    }
  }, [mobileDrawerOpen])

  const [prevHouseholdId, setPrevHouseholdId] = useState(household.id)
  if (household.id !== prevHouseholdId) {
    setPrevHouseholdId(household.id)
    setIsSwitchingHousehold(false)
  }

  const handleSignOut = async () => {
    setAccountMenuOpen(false)
    setMobileDrawerOpen(false)
    try {
      await logoutUser()
    } catch {
      // Proceed with navigation even if server fails
    }
    onNavigate('/login')
  }

  const handleNavClick = (sectionId?: string) => {
    setMobileDrawerOpen(false)
    if (sectionId) {
      const el = document.getElementById(sectionId)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth' })
        el.focus({ preventScroll: true })
        return
      }
    }
    onNavigate('/dashboard')
  }

  const roleDisplay = currentUser.role === 'administrator' ? 'Household Administrator' : 'Adult Member'
  const hasMultipleHouseholds = availableHouseholds.length > 1

  return (
    <div className="admin-layout">
      {/* Skip to Content for Accessibility */}
      <a href="#household-main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Desktop Sidebar Navigation */}
      <aside className="admin-sidebar" aria-label="Household Workspace Navigation">
        <div className="sidebar-brand">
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
        </div>

        <nav className="sidebar-nav" aria-label="Workspace sections">
          <button
            type="button"
            className={`nav-link ${activeNav === 'overview' ? 'active' : ''}`}
            aria-current={activeNav === 'overview' ? 'page' : undefined}
            onClick={() => handleNavClick()}
          >
            <span>Overview</span>
          </button>
          <button
            type="button"
            className={`nav-link ${activeNav === 'activities' ? 'active' : ''}`}
            aria-current={activeNav === 'activities' ? 'page' : undefined}
            onClick={() => {
              setMobileDrawerOpen(false)
              onNavigate('/activities')
            }}
          >
            <span>Activities</span>
          </button>
          <button
            type="button"
            className={`nav-link ${activeNav === 'conversation' ? 'active' : ''}`}
            aria-current={activeNav === 'conversation' ? 'page' : undefined}
            onClick={() => {
              setMobileDrawerOpen(false)
              onNavigate('/assistant/conversation')
            }}
          >
            <span>Conversation</span>
          </button>
          <button
            type="button"
            className={`nav-link ${activeNav === 'tools' ? 'active' : ''}`}
            aria-current={activeNav === 'tools' ? 'page' : undefined}
            onClick={() => {
              setMobileDrawerOpen(false)
              onNavigate('/assistant/tools')
            }}
          >
            <span>Assistant tools</span>
          </button>
          <button
            type="button"
            className="nav-link"
            onClick={() => handleNavClick(currentUser.role === 'administrator' ? 'members-heading' : 'member-directory-heading')}
          >
            <span>Members & Access</span>
          </button>
          <button
            type="button"
            className="nav-link"
            onClick={() => handleNavClick('managed-profiles-heading')}
          >
            <span>Managed Profiles</span>
          </button>
          <button
            type="button"
            className="nav-link"
            onClick={() => {
              setPrivacyModalOpen(true)
            }}
          >
            <span>Household Privacy</span>
          </button>
        </nav>

        <footer className="sidebar-footer">
          <div className="sidebar-footer-role">{roleDisplay}</div>
          <div className="sidebar-footer-household">{household.name}</div>
        </footer>
      </aside>

      {/* Main Workspace Area */}
      <div className="admin-main">
        {/* Top Header Bar */}
        <header className="admin-topbar">
          <div className="topbar-left">
            {/* Mobile Navigation Drawer Toggle */}
            <button
              ref={mobileToggleRef}
              type="button"
              className="mobile-nav-toggle"
              aria-label="Open navigation menu"
              aria-expanded={mobileDrawerOpen}
              aria-controls="mobile-nav-drawer"
              onClick={() => setMobileDrawerOpen(true)}
            >
              <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                <path
                  fillRule="evenodd"
                  d="M3 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1zm0 5a1 1 0 011-1h12a1 1 0 110 2H4a1 1 0 01-1-1z"
                  clipRule="evenodd"
                />
              </svg>
            </button>

            {/* Household Context / Selector */}
            <div className="topbar-household-badge" ref={householdMenuRef}>
              <span className="household-pill">Household</span>
              {hasMultipleHouseholds ? (
                <div style={{ position: 'relative' }}>
                  <button
                    type="button"
                    className="household-name-display household-selector-btn"
                    onClick={() => setHouseholdMenuOpen((prev) => !prev)}
                    aria-expanded={householdMenuOpen}
                    aria-haspopup="true"
                    aria-label={`Current household: ${household.name}. Switch household`}
                  >
                    <span className="household-name-text">{household.name}</span>
                    <span className="dropdown-caret" aria-hidden="true">▼</span>
                  </button>

                  {householdMenuOpen && (
                    <div
                      className="account-dropdown household-dropdown-menu"
                      role="menu"
                      aria-label="Switch household"
                    >
                      <div className="dropdown-user-info">
                        <div style={{ fontSize: '0.75rem', fontWeight: 600, color: 'var(--color-ink-muted)' }}>
                          Switch household
                        </div>
                      </div>
                      {availableHouseholds.map((h) => (
                        <button
                          key={h.id}
                          type="button"
                          className="dropdown-item"
                          role="menuitem"
                          aria-current={h.id === household.id ? 'true' : undefined}
                          onClick={() => {
                            setHouseholdMenuOpen(false)
                            if (h.id !== household.id && onSelectHousehold) {
                              setIsSwitchingHousehold(true)
                              onSelectHousehold(h.id)
                            }
                          }}
                          style={{
                            fontWeight: h.id === household.id ? 600 : 400,
                            color: h.id === household.id ? 'var(--color-forest-700)' : 'inherit',
                            backgroundColor: h.id === household.id ? 'var(--color-forest-50)' : 'transparent',
                          }}
                        >
                          {h.name} {h.id === household.id && '✓'}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <span className="household-name-display">{household.name}</span>
              )}
            </div>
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
              <span className="account-trigger-name">{currentUser.displayName}</span>
              <span className="dropdown-caret" aria-hidden="true">▼</span>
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
                  className="dropdown-item dropdown-item-danger"
                  role="menuitem"
                  onClick={() => {
                    setAccountMenuOpen(false)
                    setLeaveError(null)
                    setLeaveModalOpen(true)
                  }}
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
        <main id="household-main-content" className="admin-content" tabIndex={-1}>
          {isSwitchingHousehold ? (
            <div
              className="context-loading-indicator"
              role="status"
              aria-live="polite"
            >
              <span>Switching household context...</span>
            </div>
          ) : (
            <>
              {isFixture && (
                <div
                  className="fixture-badge-banner"
                  role="status"
                >
                  <strong>Development inspection:</strong> {fixtureNoticeText}
                </div>
              )}

              {children}
            </>
          )}
        </main>
      </div>

      {/* Mobile Drawer (Accessible Dialog) */}
      {mobileDrawerOpen && (
        <div
          role="dialog"
          id="mobile-nav-drawer"
          aria-modal="true"
          aria-label="Navigation drawer"
          className="mobile-drawer-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) {
              setMobileDrawerOpen(false)
              mobileToggleRef.current?.focus()
            }
          }}
        >
          <div
            ref={drawerRef}
            className="mobile-drawer-panel"
            tabIndex={-1}
          >
            <div className="mobile-drawer-header">
              <div className="sidebar-brand" style={{ marginBottom: 0 }}>
                <span className="sidebar-wordmark">BreatheWise</span>
              </div>
              <button
                type="button"
                className="inline-action-btn mobile-drawer-close"
                onClick={() => {
                  setMobileDrawerOpen(false)
                  mobileToggleRef.current?.focus()
                }}
                aria-label="Close navigation"
              >
                ✕
              </button>
            </div>

            <div className="mobile-drawer-context">
              <span className="household-pill">Household</span>
              <div className="mobile-drawer-hh-name">{household.name}</div>
              <div className="mobile-drawer-role">{roleDisplay}</div>
            </div>

            <nav className="mobile-drawer-nav" aria-label="Mobile navigation">
              <button
                type="button"
                className={`nav-link ${activeNav === 'overview' ? 'active' : ''}`}
                onClick={() => handleNavClick()}
              >
                Overview
              </button>
              <button
                type="button"
                className={`nav-link ${activeNav === 'activities' ? 'active' : ''}`}
                onClick={() => {
                  setMobileDrawerOpen(false)
                  onNavigate('/activities')
                }}
              >
                Activities
              </button>
              <button
                type="button"
                className={`nav-link ${activeNav === 'conversation' ? 'active' : ''}`}
                onClick={() => {
                  setMobileDrawerOpen(false)
                  onNavigate('/assistant/conversation')
                }}
              >
                Conversation
              </button>
              <button
                type="button"
                className={`nav-link ${activeNav === 'tools' ? 'active' : ''}`}
                onClick={() => {
                  setMobileDrawerOpen(false)
                  onNavigate('/assistant/tools')
                }}
              >
                Assistant tools
              </button>
              <button
                type="button"
                className="nav-link"
                onClick={() => handleNavClick(currentUser.role === 'administrator' ? 'members-heading' : 'member-directory-heading')}
              >
                Members & Access
              </button>
              <button
                type="button"
                className="nav-link"
                onClick={() => handleNavClick('managed-profiles-heading')}
              >
                Managed Profiles
              </button>
              <button
                type="button"
                className="nav-link"
                onClick={() => {
                  setMobileDrawerOpen(false)
                  setPrivacyModalOpen(true)
                }}
              >
                Household Privacy
              </button>
            </nav>

            <div className="mobile-drawer-footer">
              <button
                type="button"
                className="submit-btn"
                style={{ width: '100%', marginBottom: '0.5rem', fontSize: '0.8125rem' }}
                onClick={() => {
                  setMobileDrawerOpen(false)
                  setSecurityModalOpen(true)
                }}
              >
                Account Security
              </button>
              <button
                type="button"
                className="inline-action-btn"
                style={{ width: '100%', textAlign: 'center', fontSize: '0.8125rem' }}
                onClick={handleSignOut}
              >
                Sign out
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Account Security Modal */}
      <AccountSecurityModal
        isOpen={securityModalOpen}
        onClose={() => setSecurityModalOpen(false)}
        onSignOutAllComplete={() => {
          setSecurityModalOpen(false)
          onNavigate('/login')
        }}
      />

      {/* Household Privacy Modal */}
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
