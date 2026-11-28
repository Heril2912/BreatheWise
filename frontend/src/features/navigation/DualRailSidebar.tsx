import { useState, useEffect, useRef, type MouseEvent as ReactMouseEvent } from 'react'
import { logoutUser } from '../../api/auth'
import { getInitials } from '../../shared/formatters'
import {
  subscribeHomeAirCounts,
  refreshHomeAirCounts,
  clearHomeAirCounts,
  type HomeAirCounts,
} from './homeAirCounts'
import './DualRailSidebar.css'

export interface SidebarHouseholdContext {
  id: string
  name: string
  timezone?: string
}

export interface SidebarUserContext {
  id: string
  displayName: string
  role: 'administrator' | 'member'
}

export type WorkspaceNavId =
  | 'overview'
  | 'assistant'
  | 'planner'
  | 'journeys'
  | 'home-air'
  | 'household'
  | 'members'
  | 'profiles'
  | 'privacy'

export interface DualRailSidebarProps {
  household?: SidebarHouseholdContext
  availableHouseholds?: SidebarHouseholdContext[]
  onSelectHousehold?: (householdId: string) => void
  currentUser: SidebarUserContext
  activeNav?: WorkspaceNavId
  onNavigate: (route: string, sectionId?: string) => void
  onOpenPrivacy?: () => void
  onOpenSecurity?: () => void
  onOpenLeaveHousehold?: () => void
  onSignOut?: () => void
  /** Mobile drawer or Assistant overlay drawer */
  isDrawerOnly?: boolean
  isOpen?: boolean
  onClose?: () => void
  /** Controlled expanded/collapsed state for persistent desktop/tablet sidebar */
  isExpanded?: boolean
  isTabletOverlay?: boolean
  onToggleExpand?: () => void
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function DualRailSidebar({
  household = { id: 'default', name: 'My Household' },
  availableHouseholds = [],
  onSelectHousehold,
  currentUser,
  activeNav = 'overview',
  onNavigate,
  onOpenPrivacy,
  onOpenSecurity,
  onOpenLeaveHousehold,
  onSignOut,
  isDrawerOnly = false,
  isOpen = false,
  onClose,
  isExpanded = true,
  isTabletOverlay = false,
  onToggleExpand,
}: DualRailSidebarProps) {
  const [householdMenuOpen, setHouseholdMenuOpen] = useState(false)
  const [utilityMenuOpen, setUtilityMenuOpen] = useState(false)
  const [homeAirExpanded, setHomeAirExpanded] = useState<boolean>(
    activeNav === 'home-air'
  )
  const [homeAirCounts, setHomeAirCounts] = useState<HomeAirCounts | null>(null)
  const [currentHash, setCurrentHash] = useState<string>(() =>
    typeof window !== 'undefined' ? window.location.hash : ''
  )

  const householdMenuRef = useRef<HTMLDivElement>(null)
  const utilityMenuRef = useRef<HTMLDivElement>(null)
  const drawerPanelRef = useRef<HTMLDivElement>(null)
  const sidebarAsideRef = useRef<HTMLElement>(null)

  // Keep Home Air disclosure synced when entering Home Air directly
  useEffect(() => {
    if (activeNav === 'home-air') {
      setHomeAirExpanded(true)
    }
  }, [activeNav])

  // Track URL hash so Home Air sub-links reflect exact active section
  useEffect(() => {
    const syncHash = () => setCurrentHash(window.location.hash)
    window.addEventListener('hashchange', syncHash)
    window.addEventListener('popstate', syncHash)
    return () => {
      window.removeEventListener('hashchange', syncHash)
      window.removeEventListener('popstate', syncHash)
    }
  }, [])

  // Subscribe to real Home Air counts (strictly scoped to active household)
  useEffect(() => {
    if (household.id && household.id !== 'default') {
      void refreshHomeAirCounts(household.id)
    } else {
      clearHomeAirCounts()
    }
    const unsubscribe = subscribeHomeAirCounts((next) => {
      if (!next || next.householdId === household.id) {
        setHomeAirCounts(next)
      } else {
        setHomeAirCounts(null)
      }
    })
    return unsubscribe
  }, [household.id])

  useEffect(() => {
    const handleFocus = () => {
      if (household.id && household.id !== 'default') {
        void refreshHomeAirCounts(household.id)
      }
    }
    window.addEventListener('focus', handleFocus)
    return () => window.removeEventListener('focus', handleFocus)
  }, [household.id])

  // Close menus on outside click
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (
        householdMenuRef.current &&
        !householdMenuRef.current.contains(e.target as Node)
      ) {
        setHouseholdMenuOpen(false)
      }
      if (
        utilityMenuRef.current &&
        !utilityMenuRef.current.contains(e.target as Node)
      ) {
        setUtilityMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  // Modal focus containment + Escape handling when rendered as overlay drawer
  useEffect(() => {
    if (!isDrawerOnly || !isOpen) return
    const prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    const panel = drawerPanelRef.current
    const focusFirst = () => {
      if (!panel) return
      const focusables = panel.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)
      if (focusables.length > 0) {
        focusables[0].focus()
      } else {
        panel.focus()
      }
    }
    const raf = requestAnimationFrame(focusFirst)

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        if (householdMenuOpen) {
          setHouseholdMenuOpen(false)
        } else if (utilityMenuOpen) {
          setUtilityMenuOpen(false)
        } else {
          onClose?.()
        }
        return
      }
      if (e.key === 'Tab' && panel) {
        const focusables = Array.from(
          panel.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)
        ).filter((el) => el.offsetParent !== null)
        if (focusables.length === 0) return
        const first = focusables[0]
        const last = focusables[focusables.length - 1]
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          last.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault()
          first.focus()
        }
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => {
      cancelAnimationFrame(raf)
      document.body.style.overflow = prevOverflow
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [isDrawerOnly, isOpen, onClose, householdMenuOpen, utilityMenuOpen])

  // Close menus on Escape in non-drawer desktop/tablet mode
  useEffect(() => {
    if (isDrawerOnly) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (householdMenuOpen) setHouseholdMenuOpen(false)
        if (utilityMenuOpen) setUtilityMenuOpen(false)
        if (isTabletOverlay && isExpanded && onToggleExpand) {
          onToggleExpand()
        }
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [
    isDrawerOnly,
    householdMenuOpen,
    utilityMenuOpen,
    isTabletOverlay,
    isExpanded,
    onToggleExpand,
  ])

  const handleLinkNav = (
    e: ReactMouseEvent<HTMLAnchorElement>,
    route: string,
    sectionId?: string
  ) => {
    e.preventDefault()
    setHouseholdMenuOpen(false)
    setUtilityMenuOpen(false)
    onClose?.()

    if (sectionId) {
      const targetUrl = `${route}#${sectionId}`
      setCurrentHash(`#${sectionId}`)
      if (window.location.pathname === route) {
        window.history.replaceState({}, '', targetUrl)
        const el = document.getElementById(sectionId)
        if (el) {
          el.scrollIntoView({ behavior: 'smooth' })
          el.focus({ preventScroll: true })
          return
        }
      }
      onNavigate(targetUrl, sectionId)
      return
    }

    setCurrentHash('')
    onNavigate(route)
  }

  const handleSignOut = async () => {
    setUtilityMenuOpen(false)
    onClose?.()
    clearHomeAirCounts()
    try {
      await logoutUser()
    } catch {
      // Proceed even on server error
    }
    if (onSignOut) {
      onSignOut()
    } else {
      onNavigate('/login')
    }
  }

  const roleDisplay =
    currentUser.role === 'administrator' ? 'Administrator' : 'Adult Member'
  const hasMultipleHouseholds = availableHouseholds.length > 1

  const showLabels = isDrawerOnly || isExpanded

  const primaryNav = [
    {
      id: 'overview' as const,
      label: 'Home',
      route: '/',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
          <polyline points="9 22 9 12 15 12 15 22" />
        </svg>
      ),
    },
    {
      id: 'assistant' as const,
      label: 'Assistant',
      route: '/assistant',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="6" />
          <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
        </svg>
      ),
    },
    {
      id: 'planner' as const,
      label: 'Schedule',
      route: '/planner',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <rect x="3" y="4" width="18" height="18" rx="2" />
          <line x1="16" y1="2" x2="16" y2="6" />
          <line x1="8" y1="2" x2="8" y2="6" />
          <line x1="3" y1="10" x2="21" y2="10" />
        </svg>
      ),
    },
    {
      id: 'household' as const,
      label: 'Household',
      route: '/household',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
      ),
    },
    {
      id: 'journeys' as const,
      label: 'Journeys',
      route: '/journeys',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="5.5" cy="17.5" r="3.5" />
          <circle cx="18.5" cy="17.5" r="3.5" />
          <path d="M15 6a1 1 0 1 0 0-2 1 1 0 0 0 0 2zm-3 11.5L9 12l3-3 2.5 3h3" />
        </svg>
      ),
    },
    {
      id: 'home-air' as const,
      label: 'Home Air',
      route: '/home-air',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z" />
        </svg>
      ),
      subItems: [
        {
          id: 'actions-heading',
          label: 'Action plan',
          route: '/home-air',
          sectionId: 'actions-heading',
          count:
            homeAirCounts && homeAirCounts.todoActions > 0
              ? homeAirCounts.todoActions
              : undefined,
        },
        {
          id: 'filters-heading',
          label: 'Filters',
          route: '/home-air',
          sectionId: 'filters-heading',
          count:
            homeAirCounts && homeAirCounts.dueFilters > 0
              ? homeAirCounts.dueFilters
              : undefined,
        },
      ],
    },
  ]

  const secondaryNav = [
    {
      id: 'profiles' as const,
      label: 'Profiles',
      route: '/household',
      sectionId: 'managed-profiles-heading',
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
        </svg>
      ),
    },
  ]

  const sidebarContent = (
    <>
      {/* Brand Header & Collapse/Close Toggle */}
      <div className={`bw-nav-brand-row ${showLabels ? '' : 'is-collapsed'}`}>
        <a
          href="/"
          className="bw-nav-brand-link"
          onClick={(e) => handleLinkNav(e, '/')}
          aria-label="BreatheWise Home"
          title={showLabels ? undefined : 'BreatheWise'}
        >
          <span className="bw-nav-logo-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z" />
              <path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12" />
            </svg>
          </span>
          {showLabels && <span className="bw-nav-brand-name">BreatheWise</span>}
        </a>

        {isDrawerOnly ? (
          <button
            type="button"
            className="bw-nav-collapse-btn"
            onClick={onClose}
            aria-label="Close navigation menu"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        ) : (
          onToggleExpand && (
            <button
              type="button"
              className="bw-nav-collapse-btn"
              onClick={onToggleExpand}
              aria-expanded={isExpanded}
              aria-label={isExpanded ? 'Collapse sidebar' : 'Expand sidebar'}
              title={isExpanded ? 'Collapse sidebar' : 'Expand sidebar'}
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                {isExpanded ? (
                  <polyline points="15 18 9 12 15 6" />
                ) : (
                  <polyline points="9 18 15 12 9 6" />
                )}
              </svg>
            </button>
          )
        )}
      </div>

      {/* Household Switcher */}
      {showLabels && (
        <div className="bw-nav-household-box" ref={householdMenuRef}>
          {hasMultipleHouseholds && onSelectHousehold ? (
            <>
              <button
                type="button"
                className="bw-nav-household-btn"
                onClick={() => setHouseholdMenuOpen((prev) => !prev)}
                aria-expanded={householdMenuOpen}
                aria-label={`Current household: ${household.name}. Switch household`}
                title={household.name}
              >
                <div className="bw-nav-household-meta">
                  <span className="bw-nav-household-name">{household.name}</span>
                  <span className="bw-nav-household-role">{roleDisplay}</span>
                </div>
                <svg className="bw-nav-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <polyline points="6 9 12 15 18 9" />
                </svg>
              </button>

              {householdMenuOpen && (
                <div className="bw-nav-popover" aria-label="Available households">
                  {availableHouseholds.map((h) => {
                    const current = h.id === household.id
                    return (
                      <button
                        key={h.id}
                        type="button"
                        className={`bw-nav-popover-item ${current ? 'is-active' : ''}`}
                        onClick={() => {
                          setHouseholdMenuOpen(false)
                          if (!current) onSelectHousehold(h.id)
                        }}
                      >
                        <span className="bw-nav-popover-label">{h.name}</span>
                        {current && <span aria-hidden="true">✓</span>}
                      </button>
                    )
                  })}
                </div>
              )}
            </>
          ) : (
            <div className="bw-nav-household-static" title={household.name}>
              <span className="bw-nav-household-name">{household.name}</span>
              <span className="bw-nav-household-role">{roleDisplay}</span>
            </div>
          )}
        </div>
      )}

      {/* Primary Semantic Nav */}
      <nav className="bw-nav-scroll" aria-label="Workspace navigation">
        <ul className="bw-nav-list">
          {primaryNav.map((item) => {
            const isOverviewActive =
              item.id === 'overview' &&
              activeNav === 'overview' &&
              currentHash !== '#members-heading' &&
              currentHash !== '#member-directory-heading' &&
              currentHash !== '#managed-profiles-heading'
            const isActive =
              item.id === 'overview'
                ? isOverviewActive
                : activeNav === item.id &&
                  (!item.subItems ||
                    (currentHash !== '#actions-heading' &&
                      currentHash !== '#filters-heading'))

            if (item.subItems) {
              return (
                <li key={item.id} className="bw-nav-item-group">
                  <div className={`bw-nav-split-row ${activeNav === 'home-air' ? 'has-active' : ''}`}>
                    <a
                      href={item.route}
                      className={`bw-nav-link ${isActive ? 'is-active' : ''} ${
                        showLabels ? '' : 'is-icon-only'
                      }`}
                      aria-current={isActive ? 'page' : undefined}
                      title={showLabels ? undefined : item.label}
                      aria-label={showLabels ? undefined : item.label}
                      onClick={(e) => handleLinkNav(e, item.route)}
                    >
                      <span className="bw-nav-icon">{item.icon}</span>
                      {showLabels && <span className="bw-nav-label">{item.label}</span>}
                    </a>

                    {showLabels && (
                      <button
                        type="button"
                        className="bw-nav-disclosure-btn"
                        aria-expanded={homeAirExpanded}
                        aria-controls="bw-home-air-subnav"
                        aria-label={
                          homeAirExpanded
                            ? 'Collapse Home Air sections'
                            : 'Expand Home Air sections'
                        }
                        onClick={() => setHomeAirExpanded((prev) => !prev)}
                      >
                        <svg
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="2"
                          className={homeAirExpanded ? 'is-open' : ''}
                          aria-hidden="true"
                        >
                          <polyline points="6 9 12 15 18 9" />
                        </svg>
                      </button>
                    )}
                  </div>

                  {showLabels && homeAirExpanded && (
                    <ul id="bw-home-air-subnav" className="bw-nav-sublist">
                      {item.subItems.map((sub) => {
                        const subActive =
                          activeNav === 'home-air' &&
                          currentHash === `#${sub.sectionId}`
                        return (
                          <li key={sub.id}>
                            <a
                              href={`${sub.route}#${sub.sectionId}`}
                              className={`bw-nav-sublink ${subActive ? 'is-active' : ''}`}
                              aria-current={subActive ? 'page' : undefined}
                              onClick={(e) =>
                                handleLinkNav(e, sub.route, sub.sectionId)
                              }
                            >
                              <span className="bw-nav-sublabel">{sub.label}</span>
                              {sub.count !== undefined && (
                                <span className="bw-nav-badge">{sub.count}</span>
                              )}
                            </a>
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </li>
              )
            }

            return (
              <li key={item.id}>
                <a
                  href={item.route}
                  className={`bw-nav-link ${isActive ? 'is-active' : ''} ${
                    showLabels ? '' : 'is-icon-only'
                  }`}
                  aria-current={isActive ? 'page' : undefined}
                  title={showLabels ? undefined : item.label}
                  aria-label={showLabels ? undefined : item.label}
                  onClick={(e) => handleLinkNav(e, item.route)}
                >
                  <span className="bw-nav-icon">{item.icon}</span>
                  {showLabels && <span className="bw-nav-label">{item.label}</span>}
                </a>
              </li>
            )
          })}
        </ul>

        {/* Quieter Secondary Group: Household & Profiles */}
        <div className="bw-nav-section-divider" />
        {showLabels && <div className="bw-nav-group-heading">Household</div>}
        <ul className="bw-nav-list">
          {secondaryNav.map((item) => {
            const subActive =
              (activeNav === item.id ||
                (activeNav === 'overview' &&
                  currentHash === `#${item.sectionId}`))
            return (
              <li key={item.id}>
                <a
                  href={`${item.route}#${item.sectionId}`}
                  className={`bw-nav-link is-secondary ${subActive ? 'is-active' : ''} ${
                    showLabels ? '' : 'is-icon-only'
                  }`}
                  aria-current={subActive ? 'page' : undefined}
                  title={showLabels ? undefined : item.label}
                  aria-label={showLabels ? undefined : item.label}
                  onClick={(e) => handleLinkNav(e, item.route, item.sectionId)}
                >
                  <span className="bw-nav-icon">{item.icon}</span>
                  {showLabels && <span className="bw-nav-label">{item.label}</span>}
                </a>
              </li>
            )
          })}
        </ul>
      </nav>

      {/* Lower Utility Area (Rendered Once) */}
      <div className="bw-nav-footer" ref={utilityMenuRef}>
        {(onOpenPrivacy || onOpenSecurity || onOpenLeaveHousehold) && (
          <button
            type="button"
            className={`bw-nav-utility-btn ${showLabels ? '' : 'is-icon-only'}`}
            onClick={() => {
              if (onOpenPrivacy && !onOpenSecurity && !onOpenLeaveHousehold) {
                onClose?.()
                onOpenPrivacy()
              } else {
                setUtilityMenuOpen((prev) => !prev)
              }
            }}
            aria-expanded={
              onOpenSecurity || onOpenLeaveHousehold ? utilityMenuOpen : undefined
            }
            aria-label={showLabels ? undefined : 'Settings'}
            title={showLabels ? undefined : 'Settings'}
          >
            <span className="bw-nav-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
                <circle cx="12" cy="12" r="3" />
              </svg>
            </span>
            {showLabels && <span className="bw-nav-label">Settings</span>}
          </button>
        )}

        {utilityMenuOpen && (
          <div className="bw-nav-popover bw-nav-utility-popover" aria-label="Account and household settings">
            <div className="bw-nav-popover-header">
              <span className="bw-nav-popover-user">{currentUser.displayName}</span>
              <span className="bw-nav-popover-sub">{roleDisplay}</span>
            </div>
            {onOpenPrivacy && (
              <button
                type="button"
                className="bw-nav-popover-item"
                onClick={() => {
                  setUtilityMenuOpen(false)
                  onClose?.()
                  onOpenPrivacy()
                }}
              >
                Household privacy
              </button>
            )}
            {onOpenSecurity && (
              <button
                type="button"
                className="bw-nav-popover-item"
                onClick={() => {
                  setUtilityMenuOpen(false)
                  onClose?.()
                  onOpenSecurity()
                }}
              >
                Account security
              </button>
            )}
            {onOpenLeaveHousehold && (
              <button
                type="button"
                className="bw-nav-popover-item is-danger"
                onClick={() => {
                  setUtilityMenuOpen(false)
                  onClose?.()
                  onOpenLeaveHousehold()
                }}
              >
                Leave household
              </button>
            )}
          </div>
        )}

        <div className={`bw-nav-account-row ${showLabels ? '' : 'is-collapsed'}`}>
          {showLabels && (
            <div className="bw-nav-account-chip" title={currentUser.displayName}>
              <span className="bw-nav-avatar" aria-hidden="true">
                {getInitials(currentUser.displayName)}
              </span>
              <span className="bw-nav-account-name">{currentUser.displayName}</span>
            </div>
          )}

          <button
            type="button"
            className={`bw-nav-signout-btn ${showLabels ? '' : 'is-icon-only'}`}
            onClick={handleSignOut}
            aria-label={showLabels ? undefined : 'Sign out'}
            title={showLabels ? undefined : 'Sign out'}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
            {showLabels && <span>Sign out</span>}
          </button>
        </div>
      </div>
    </>
  )

  if (isDrawerOnly) {
    if (!isOpen) return null
    return (
      <div
        className="bw-nav-drawer-backdrop"
        onClick={onClose}
        role="presentation"
      >
        <div
          id="bw-mobile-nav-drawer"
          ref={drawerPanelRef}
          className="bw-nav-drawer-panel"
          role="dialog"
          aria-modal="true"
          aria-label="Household navigation"
          tabIndex={-1}
          onClick={(e) => e.stopPropagation()}
        >
          {sidebarContent}
        </div>
      </div>
    )
  }

  return (
    <>
      {isTabletOverlay && isExpanded && (
        <div
          className="bw-nav-tablet-backdrop"
          onClick={onToggleExpand}
          aria-hidden="true"
        />
      )}
      <aside
        ref={sidebarAsideRef}
        className={`bw-sidebar ${isExpanded ? 'is-expanded' : 'is-collapsed'} ${
          isTabletOverlay && isExpanded ? 'is-tablet-overlay' : ''
        }`}
        aria-label="Workspace navigation"
      >
        {sidebarContent}
      </aside>
    </>
  )
}
