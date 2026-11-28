import { useState, useRef, useEffect, type ReactNode } from 'react'
import { leaveHousehold, type MemberDirectoryEntry } from '../../api/households'
import { AccountSecurityModal } from '../auth/AccountSecurityModal'
import { HouseholdPrivacyModal } from './HouseholdPrivacyModal'
import {
  DualRailSidebar,
  type WorkspaceNavId,
} from '../navigation/DualRailSidebar'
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
  onSignOut?: () => void
  activeNav?: WorkspaceNavId
  pageTitle?: string
  isFixture?: boolean
  fixtureNoticeText?: string
  children: ReactNode
}

const SIDEBAR_STORAGE_KEY = 'bw_sidebar_expanded'

function getPageTitleForNav(nav: WorkspaceNavId, explicit?: string): string {
  if (explicit) return explicit
  switch (nav) {
    case 'assistant':
      return 'Assistant'
    case 'planner':
      return 'Planner'
    case 'journeys':
      return 'Journeys'
    case 'home-air':
      return 'Home Air'
    case 'household':
    case 'members':
      return 'Household'
    case 'profiles':
      return 'Profiles'
    case 'privacy':
      return 'Privacy'
    default:
      return 'Overview'
  }
}

export function HouseholdShell({
  household = { id: 'default', name: 'My Household', timezone: 'UTC' },
  availableHouseholds = [],
  onSelectHousehold,
  currentUser,
  members = [],
  onNavigate,
  onHouseholdLeaveSuccess,
  onSignOut,
  activeNav = 'overview',
  pageTitle,
  isFixture = false,
  fixtureNoticeText = 'Development inspection: Viewing with synthetic fixture data. Excluded from production builds.',
  children,
}: HouseholdShellProps) {
  const [viewportMode, setViewportMode] = useState<'mobile' | 'tablet' | 'desktop'>(() => {
    if (typeof window === 'undefined') return 'desktop'
    if (window.innerWidth < 768) return 'mobile'
    if (window.innerWidth < 1200) return 'tablet'
    return 'desktop'
  })

  // Desktop persisted preference (>= 1200px default expanded unless saved 'false')
  const [desktopExpanded, setDesktopExpanded] = useState<boolean>(() => {
    if (typeof window === 'undefined') return true
    try {
      const saved = localStorage.getItem(SIDEBAR_STORAGE_KEY)
      if (saved !== null) return saved === 'true'
    } catch {
      // ignore
    }
    return true
  })

  // Tablet session expansion (768-1199px defaults collapsed cleanly without overwriting desktop pref)
  const [tabletExpanded, setTabletExpanded] = useState<boolean>(false)

  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(() => {
    if (typeof window !== 'undefined') {
      return new URLSearchParams(window.location.search).get('mobileDrawer') === '1'
    }
    return false
  })

  const [securityModalOpen, setSecurityModalOpen] = useState(false)
  const [privacyModalOpen, setPrivacyModalOpen] = useState(false)
  const [leaveModalOpen, setLeaveModalOpen] = useState(false)
  const [leaveError, setLeaveError] = useState<string | null>(null)
  const [isLeaving, setIsLeaving] = useState(false)
  const [isSwitchingHousehold, setIsSwitchingHousehold] = useState(false)

  const mobileToggleRef = useRef<HTMLButtonElement>(null)
  const mainContainerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const syncViewport = () => {
      const w = window.innerWidth
      if (w < 768) setViewportMode('mobile')
      else if (w < 1200) {
        setViewportMode((prev) => {
          if (prev === 'desktop') setTabletExpanded(false)
          return 'tablet'
        })
      } else {
        setViewportMode('desktop')
        setMobileDrawerOpen(false)
      }
    }
    window.addEventListener('resize', syncViewport)
    return () => window.removeEventListener('resize', syncViewport)
  }, [])

  // Keep background main area non-interactive when mobile drawer is open
  useEffect(() => {
    const el = mainContainerRef.current
    if (!el) return
    if (viewportMode === 'mobile' && mobileDrawerOpen) {
      el.setAttribute('inert', '')
    } else {
      el.removeAttribute('inert')
    }
  }, [viewportMode, mobileDrawerOpen])

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSecurityModalOpen(false)
        setPrivacyModalOpen(false)
        setLeaveModalOpen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const [prevHouseholdId, setPrevHouseholdId] = useState(household.id)
  if (household.id !== prevHouseholdId) {
    setPrevHouseholdId(household.id)
    setIsSwitchingHousehold(false)
  }

  const handleToggleSidebar = () => {
    if (viewportMode === 'tablet') {
      setTabletExpanded((prev) => !prev)
    } else {
      setDesktopExpanded((prev) => {
        const next = !prev
        try {
          localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next))
        } catch {
          // ignore
        }
        return next
      })
    }
  }

  const handleNavClick = (route: string, sectionId?: string) => {
    setMobileDrawerOpen(false)
    if (viewportMode === 'tablet') {
      setTabletExpanded(false)
    }
    if (sectionId && window.location.pathname === route.split('#')[0]) {
      const el = document.getElementById(sectionId)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth' })
        el.focus({ preventScroll: true })
        return
      }
    }
    onNavigate(route)
  }

  const handleConfirmLeave = async () => {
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
      setLeaveError(err instanceof Error ? err.message : 'Unable to leave household.')
      setIsLeaving(false)
    }
  }

  const isSidebarExpanded =
    viewportMode === 'desktop' ? desktopExpanded : tabletExpanded
  const resolvedPageTitle = getPageTitleForNav(activeNav, pageTitle)

  return (
    <div
      className="admin-layout"
      data-sidebar-mode={
        viewportMode === 'mobile'
          ? 'mobile'
          : viewportMode === 'tablet'
            ? 'collapsed'
            : desktopExpanded
              ? 'expanded'
              : 'collapsed'
      }
    >
      <a href="#household-main-content" className="skip-link">
        Skip to main content
      </a>

      {/* Desktop & Tablet Single Sidebar (unmounted on mobile so no hidden focusable duplicates exist) */}
      {viewportMode !== 'mobile' && (
        <DualRailSidebar
          household={household}
          availableHouseholds={availableHouseholds}
          onSelectHousehold={onSelectHousehold}
          currentUser={currentUser}
          activeNav={activeNav}
          onNavigate={handleNavClick}
          onOpenPrivacy={() => setPrivacyModalOpen(true)}
          onOpenSecurity={() => setSecurityModalOpen(true)}
          onOpenLeaveHousehold={() => {
            setLeaveError(null)
            setLeaveModalOpen(true)
          }}
          onSignOut={onSignOut}
          isExpanded={isSidebarExpanded}
          isTabletOverlay={viewportMode === 'tablet'}
          onToggleExpand={handleToggleSidebar}
        />
      )}

      {/* Main Workspace Area */}
      <div className="admin-main" ref={mainContainerRef}>
        {/* Mobile 56px Top Bar (<768px only) */}
        {viewportMode === 'mobile' && (
          <header className="admin-mobile-topbar">
            <button
              ref={mobileToggleRef}
              type="button"
              className="mobile-nav-toggle"
              aria-label="Open navigation menu"
              aria-expanded={mobileDrawerOpen}
              aria-controls="bw-mobile-nav-drawer"
              onClick={() => setMobileDrawerOpen(true)}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </svg>
            </button>
            <span className="admin-mobile-title">{resolvedPageTitle}</span>
            <span className="admin-mobile-household" title={household.name}>
              {household.name}
            </span>
          </header>
        )}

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
                <div className="fixture-badge-banner" role="status">
                  <strong>Development inspection:</strong> {fixtureNoticeText}
                </div>
              )}

              {children}
            </>
          )}
        </main>
      </div>

      {/* Mobile Drawer (<768px only) */}
      {viewportMode === 'mobile' && (
        <DualRailSidebar
          household={household}
          availableHouseholds={availableHouseholds}
          onSelectHousehold={onSelectHousehold}
          currentUser={currentUser}
          activeNav={activeNav}
          onNavigate={handleNavClick}
          onOpenPrivacy={() => setPrivacyModalOpen(true)}
          onOpenSecurity={() => setSecurityModalOpen(true)}
          onOpenLeaveHousehold={() => {
            setLeaveError(null)
            setLeaveModalOpen(true)
          }}
          onSignOut={onSignOut}
          isDrawerOnly={true}
          isOpen={mobileDrawerOpen}
          onClose={() => {
            setMobileDrawerOpen(false)
            requestAnimationFrame(() => mobileToggleRef.current?.focus())
          }}
        />
      )}

      {/* Account Security Modal */}
      <AccountSecurityModal
        isOpen={securityModalOpen}
        onClose={() => setSecurityModalOpen(false)}
        onSignOutAllComplete={() => {
          setSecurityModalOpen(false)
          if (onSignOut) onSignOut()
          else onNavigate('/login')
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
          aria-label="Confirm Leaving Household"
          className="modal-overlay"
        >
          <div className="modal-card">
            <h3 className="modal-title">Leave Household</h3>
            <p className="modal-desc">
              Are you sure you want to leave <strong>{household.name}</strong>?
            </p>
            {leaveError && (
              <div className="status-banner status-banner-error" role="alert">
                <span>{leaveError}</span>
              </div>
            )}
            <div className="modal-actions">
              <button
                type="button"
                className="action-btn secondary-btn"
                onClick={() => setLeaveModalOpen(false)}
                disabled={isLeaving}
              >
                Cancel
              </button>
              <button
                type="button"
                className="action-btn danger-btn"
                onClick={handleConfirmLeave}
                disabled={isLeaving}
              >
                {isLeaving ? 'Leaving...' : 'Yes, leave household'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
