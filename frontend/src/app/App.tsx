import { useState, useEffect, useCallback, useRef } from 'react'
import '../styles/main.css'
import { getMe, type UserProfile, ApiError } from '../api/auth'
import {
  getMyHouseholds,
  getHouseholdMembers,
  type HouseholdSummary,
  type MemberDirectoryEntry,
  type HouseholdDetailResponse,
} from '../api/households'
import { sanitizeReturnTo } from '../shared/routing'
import { DevDesignSystemPage } from '../components/DevDesignSystemPage'
import { LandingPage } from '../features/landing/LandingPage'
import { LoginPage } from '../features/login/LoginPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { RecoverPage } from '../features/auth/RecoverPage'
import { DevRecoveryFixturePage } from '../features/auth/DevRecoveryFixturePage'
import { OnboardingChoicePage } from '../features/onboarding/OnboardingChoicePage'
import { CreateHouseholdPage } from '../features/onboarding/CreateHouseholdPage'
import { JoinHouseholdPage } from '../features/onboarding/JoinHouseholdPage'
import { DevOnboardingFixturePage } from '../features/onboarding/DevOnboardingFixturePage'
import {
  AdminDashboardPage,
  type HouseholdAdminViewModel,
} from '../features/household/AdminDashboardPage'
import {
  MemberDashboardPage,
  type HouseholdMemberViewModel,
} from '../features/household/MemberDashboardPage'
import { HouseholdShell } from '../features/household/HouseholdShell'
import { clearHomeAirCounts } from '../features/navigation/homeAirCounts'
import { PlannerPage } from '../features/planner/PlannerPage'
import { DailyAgendaView } from '../features/planner/DailyAgendaView'
import { JourneysPage } from '../features/journeys/JourneysPage'
import { HomeAirPage } from '../features/home-air/HomeAirPage'
import { AssistantPage } from '../features/assistant/AssistantPage'
import { TypedAssistantSection } from '../features/planner/TypedAssistantSection'
import { HouseholdPrivacyModal } from '../features/household/HouseholdPrivacyModal'
import { AccountSecurityModal } from '../features/auth/AccountSecurityModal'

export function App() {
  const [currentPath, setCurrentPath] = useState<string>(() => {
    return window.location.pathname || '/'
  })

  const [prefilledEmail, setPrefilledEmail] = useState<string>(() => {
    const params = new URLSearchParams(window.location.search)
    return params.get('email') || ''
  })

  const [returnPath, setReturnPath] = useState<string | null>(() => {
    const params = new URLSearchParams(window.location.search)
    const raw = params.get('returnTo')
    return raw ? sanitizeReturnTo(raw) : null
  })

  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null)
  const [isSessionLoading, setIsSessionLoading] = useState<boolean>(true)

  const [myHouseholds, setMyHouseholds] = useState<HouseholdSummary[]>([])
  const [activeHouseholdId, setActiveHouseholdId] = useState<string | null>(null)
  const [householdMembers, setHouseholdMembers] = useState<MemberDirectoryEntry[]>([])
  const [isHouseholdLoading, setIsHouseholdLoading] = useState<boolean>(false)

  const contextReqGen = useRef(0)
  const memberReqGen = useRef(0)

  const handleNavigate = useCallback((to: string) => {
    const [withoutHash, hashPart] = to.split('#')
    const [pathPart, queryPart] = withoutHash.split('?')
    if (queryPart) {
      const params = new URLSearchParams(queryPart)
      const emailParam = params.get('email')
      if (emailParam) {
        setPrefilledEmail(emailParam)
      }
      const returnParam = params.get('returnTo')
      if (returnParam) {
        setReturnPath(sanitizeReturnTo(returnParam))
      }
    }
    window.history.pushState({}, '', to)
    setCurrentPath(pathPart || '/')
    if (hashPart) {
      requestAnimationFrame(() => {
        setTimeout(() => {
          const el = document.getElementById(hashPart)
          if (el) {
            el.scrollIntoView({ behavior: 'smooth' })
            el.focus({ preventScroll: true })
          }
        }, 60)
      })
    } else {
      window.scrollTo({ top: 0, behavior: 'auto' })
    }
  }, [])

  const handleSignOut = useCallback(() => {
    contextReqGen.current += 1
    memberReqGen.current += 1
    clearHomeAirCounts()
    setCurrentUser(null)
    setMyHouseholds([])
    setActiveHouseholdId(null)
    setHouseholdMembers([])
    setReturnPath(null)
    handleNavigate('/login')
  }, [handleNavigate])

  const refreshHouseholdContext = useCallback(
    async (preferredId?: string) => {
      const gen = ++contextReqGen.current
      setIsHouseholdLoading(true)
      try {
        const res = await getMyHouseholds()
        if (gen !== contextReqGen.current) return

        setMyHouseholds(res.households)
        if (res.households.length > 0) {
          let selected = res.households[0]
          if (preferredId) {
            const match = res.households.find((h) => h.id === preferredId)
            if (match) selected = match
          } else if (activeHouseholdId) {
            const match = res.households.find((h) => h.id === activeHouseholdId)
            if (match) selected = match
          }
          setActiveHouseholdId(selected.id)

          const memGen = ++memberReqGen.current
          try {
            const membersRes = await getHouseholdMembers(selected.id)
            if (memGen === memberReqGen.current && gen === contextReqGen.current) {
              setHouseholdMembers(membersRes.members)
            }
          } catch {
            if (memGen === memberReqGen.current && gen === contextReqGen.current) {
              setHouseholdMembers([])
            }
          }
        } else {
          setActiveHouseholdId(null)
          setHouseholdMembers([])
        }
      } catch {
        if (gen === contextReqGen.current) {
          setMyHouseholds([])
          setActiveHouseholdId(null)
          setHouseholdMembers([])
        }
      } finally {
        if (gen === contextReqGen.current) {
          setIsHouseholdLoading(false)
        }
      }
    },
    [activeHouseholdId]
  )

  useEffect(() => {
    let isMounted = true

    getMe()
      .then(async (data) => {
        if (!isMounted) return
        setCurrentUser(data.user)
        setIsSessionLoading(false)
        await refreshHouseholdContext()
      })
      .catch((err: unknown) => {
        if (!isMounted) return
        if (err instanceof ApiError && err.status === 401) {
          setCurrentUser(null)
        } else {
          setCurrentUser(null)
        }
        setMyHouseholds([])
        setActiveHouseholdId(null)
        setHouseholdMembers([])
        setIsSessionLoading(false)
      })

    return () => {
      isMounted = false
    }
  }, [refreshHouseholdContext])

  useEffect(() => {
    const handlePopState = () => {
      setCurrentPath(window.location.pathname || '/')
      const params = new URLSearchParams(window.location.search)
      const email = params.get('email')
      if (email) {
        setPrefilledEmail(email)
      }
      const rt = params.get('returnTo')
      setReturnPath(rt ? sanitizeReturnTo(rt) : null)
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  const handleLoginSuccess = async (user: UserProfile) => {
    setCurrentUser(user)
    const fallbackDestination =
      returnPath ||
      (currentPath === '/planner' ||
      currentPath === '/activities' ||
      currentPath === '/assistant' ||
      currentPath === '/assistant/conversation' ||
      currentPath === '/assistant/tools' ||
      currentPath === '/journeys' ||
      currentPath === '/home-air'
        ? sanitizeReturnTo(currentPath)
        : '/dashboard')
    setReturnPath(null)

    try {
      const res = await getMyHouseholds()
      setMyHouseholds(res.households)
      if (res.households.length > 0) {
        setActiveHouseholdId(res.households[0].id)
        try {
          const membersRes = await getHouseholdMembers(res.households[0].id)
          setHouseholdMembers(membersRes.members)
        } catch {
          setHouseholdMembers([])
        }
        handleNavigate(fallbackDestination)
      } else {
        handleNavigate('/onboarding/household')
      }
    } catch {
      handleNavigate('/onboarding/household')
    }
  }

  const handleRegisterSuccess = (registeredEmail: string) => {
    setPrefilledEmail(registeredEmail)
    window.history.pushState(
      {},
      '',
      `/login?email=${encodeURIComponent(registeredEmail)}`
    )
    setCurrentPath('/login')
  }

  const handleHouseholdCreated = async (detail: HouseholdDetailResponse) => {
    await refreshHouseholdContext(detail.household.id)
    handleNavigate('/dashboard')
  }

  const handleSelectHousehold = async (hhId: string) => {
    if (hhId === activeHouseholdId) return
    clearHomeAirCounts()
    setActiveHouseholdId(hhId)
    setHouseholdMembers([])
    const memGen = ++memberReqGen.current
    try {
      const membersRes = await getHouseholdMembers(hhId)
      if (memGen === memberReqGen.current) {
        setHouseholdMembers(membersRes.members)
      }
    } catch {
      if (memGen === memberReqGen.current) {
        setHouseholdMembers([])
      }
    }
  }

  // Development-only Fixture Routes (strictly excluded in production builds)
  if (import.meta.env.DEV && currentPath === '/dev-design-system') {
    return <DevDesignSystemPage onNavigate={handleNavigate} />
  }

  if (import.meta.env.DEV && currentPath === '/dev-recovery-codes') {
    return <DevRecoveryFixturePage onNavigate={handleNavigate} />
  }

  if (import.meta.env.DEV && currentPath === '/dev-onboarding-fixture') {
    return <DevOnboardingFixturePage onNavigate={handleNavigate} />
  }

  if (import.meta.env.DEV && currentPath === '/dev-onboarding-choice') {
    return <OnboardingChoicePage onNavigate={handleNavigate} />
  }

  if (import.meta.env.DEV && currentPath === '/dev-sidebar-test') {
    return (
      <AdminDashboardPage
        onNavigate={handleNavigate}
        onSignOut={handleSignOut}
        isFixture={true}
      />
    )
  }

  if (import.meta.env.DEV && currentPath === '/dev-homeair-test') {
    return (
      <HomeAirPage
        onNavigate={handleNavigate}
        household={{
          id: 'hh-sharma-123',
          name: 'Sharma Residence',
          timezone: 'Asia/Kolkata',
        }}
        currentUser={{ id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' }}
        onSignOut={handleSignOut}
        isFixture={true}
      />
    )
  }

  if (import.meta.env.DEV && currentPath === '/dev-assistant-test') {
    return (
      <AssistantPage
        onNavigate={handleNavigate}
        household={{
          id: 'hh-sharma-123',
          name: 'Sharma Residence',
          timezone: 'Asia/Kolkata',
        }}
        currentUser={{ id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' }}
        onSignOut={handleSignOut}
        isFixture={true}
      />
    )
  }

  if (import.meta.env.DEV && currentPath === '/dev-modal-privacy') {
    return (
      <HouseholdPrivacyModal
        isOpen={true}
        onClose={() => handleNavigate('/dashboard')}
        householdId="hh-sharma-123"
        householdName="Sharma Residence"
        members={[
          {
            user_id: 'usr-1',
            display_name: 'Priya Sharma',
            role: 'administrator',
            is_current_user: true,
          },
          {
            user_id: 'usr-2',
            display_name: 'Rajesh Sharma',
            role: 'member',
            is_current_user: false,
          },
        ]}
      />
    )
  }

  if (import.meta.env.DEV && currentPath === '/dev-modal-security') {
    return (
      <AccountSecurityModal
        isOpen={true}
        onClose={() => handleNavigate('/dashboard')}
        onSignOutAllComplete={handleSignOut}
      />
    )
  }

  // Explicit dev fixture routes with ?fixture=1
  if (import.meta.env.DEV && window.location.search.includes('fixture=1')) {
    if (currentPath === '/household/admin') {
      return (
        <AdminDashboardPage
          onNavigate={handleNavigate}
          onSignOut={handleSignOut}
          isFixture={true}
        />
      )
    }
    if (currentPath === '/household/member') {
      return (
        <MemberDashboardPage
          onNavigate={handleNavigate}
          onSignOut={handleSignOut}
          isFixture={true}
        />
      )
    }
    if (currentPath === '/assistant' || currentPath === '/assistant/conversation') {
      return (
        <AssistantPage
          onNavigate={handleNavigate}
          household={{
            id: 'hh-sharma-123',
            name: 'Sharma Residence',
            timezone: 'Asia/Kolkata',
          }}
          currentUser={{ id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' }}
          onSignOut={handleSignOut}
          isFixture={true}
        />
      )
    }
    if (currentPath === '/planner' || currentPath === '/activities') {
      return (
        <PlannerPage
          onNavigate={handleNavigate}
          household={{
            id: 'hh-sharma-123',
            name: 'Sharma Residence',
            timezone: 'Asia/Kolkata',
          }}
          currentUser={{ id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' }}
          onSignOut={handleSignOut}
          isFixture={true}
        />
      )
    }
    if (currentPath === '/journeys') {
      return (
        <JourneysPage
          onNavigate={handleNavigate}
          household={{
            id: 'hh-sharma-123',
            name: 'Sharma Residence',
            timezone: 'Asia/Kolkata',
          }}
          currentUser={{ id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' }}
          onSignOut={handleSignOut}
          isFixture={true}
        />
      )
    }
    if (currentPath === '/home-air') {
      return (
        <HomeAirPage
          onNavigate={handleNavigate}
          household={{
            id: 'hh-sharma-123',
            name: 'Sharma Residence',
            timezone: 'Asia/Kolkata',
          }}
          currentUser={{ id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' }}
          onSignOut={handleSignOut}
          isFixture={true}
        />
      )
    }
  }

  // Public landing route
  if (currentPath === '/' || currentPath === '/welcome') {
    return <LandingPage onNavigate={handleNavigate} isLoggedIn={Boolean(currentUser)} />
  }

  // Public auth routes
  if (currentPath === '/register') {
    return (
      <RegisterPage
        onNavigate={handleNavigate}
        onRegisterSuccess={handleRegisterSuccess}
      />
    )
  }

  if (currentPath === '/recover') {
    return <RecoverPage onNavigate={handleNavigate} />
  }

  if (currentPath === '/login') {
    return (
      <LoginPage
        key={prefilledEmail}
        onNavigate={handleNavigate}
        onLoginSuccess={handleLoginSuccess}
        initialEmail={prefilledEmail}
      />
    )
  }

  const isProtectedRoute =
    currentPath.startsWith('/onboarding') ||
    currentPath.startsWith('/household') ||
    currentPath === '/dashboard' ||
    currentPath.startsWith('/assistant') ||
    currentPath === '/planner' ||
    currentPath === '/activities' ||
    currentPath === '/journeys' ||
    currentPath === '/home-air'

  if ((isSessionLoading || isHouseholdLoading) && isProtectedRoute) {
    return (
      <div
        style={{
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          height: '100vh',
          backgroundColor: 'var(--bw-color-bg, #1C1D20)',
          fontFamily: 'var(--bw-font-sans)',
          color: 'var(--bw-color-text-muted, #B4B8B2)',
          fontSize: '0.875rem',
        }}
      >
        <span>Verifying secure household context...</span>
      </div>
    )
  }

  if (!currentUser && isProtectedRoute) {
    return (
      <LoginPage
        key={prefilledEmail}
        onNavigate={handleNavigate}
        onLoginSuccess={handleLoginSuccess}
        initialEmail={prefilledEmail}
      />
    )
  }

  // Onboarding routes
  if (currentPath === '/onboarding/household') {
    return <OnboardingChoicePage onNavigate={handleNavigate} />
  }

  if (currentPath === '/onboarding/household/create') {
    return (
      <CreateHouseholdPage
        onNavigate={handleNavigate}
        onHouseholdCreated={handleHouseholdCreated}
      />
    )
  }

  if (currentPath === '/onboarding/household/join') {
    return (
      <JoinHouseholdPage
        onNavigate={handleNavigate}
        onJoinedSuccess={async (joinedHhId) => {
          await refreshHouseholdContext(joinedHhId)
          handleNavigate('/dashboard')
        }}
      />
    )
  }

  const activeHousehold = myHouseholds.find((h) => h.id === activeHouseholdId)
  const availableContexts = myHouseholds.map((h) => ({
    id: h.id,
    name: h.name,
    timezone: h.timezone,
  }))

  // Public intro routes (/welcome, /about)
  if (currentPath === '/welcome' || currentPath === '/about') {
    return <LandingPage onNavigate={handleNavigate} isLoggedIn={Boolean(currentUser)} />
  }

  // Auth-aware root (/) and workspace routes require an active household when signed in
  const isSignedInRoot = currentPath === '/' && Boolean(currentUser) && !isSessionLoading
  if (
    isSignedInRoot ||
    currentPath === '/assistant' ||
    currentPath === '/assistant/conversation' ||
    currentPath === '/assistant/tools' ||
    currentPath === '/planner' ||
    currentPath === '/activities' ||
    currentPath === '/journeys' ||
    currentPath === '/home-air' ||
    currentPath === '/dashboard' ||
    currentPath === '/household' ||
    currentPath === '/household/admin' ||
    currentPath === '/household/member'
  ) {
    if (!activeHousehold || myHouseholds.length === 0) {
      return <OnboardingChoicePage onNavigate={handleNavigate} />
    }

    const hhContext = {
      id: activeHousehold.id,
      name: activeHousehold.name,
      timezone: activeHousehold.timezone,
    }
    const role: 'administrator' | 'member' =
      activeHousehold.role === 'administrator' ? 'administrator' : 'member'
    const userContext = {
      id: currentUser?.id || '',
      displayName: currentUser?.displayName || '',
      role,
    }

    if (currentPath === '/' || currentPath === '/dashboard') {
      return (
        <DailyAgendaView
          mode="home"
          onNavigate={handleNavigate}
          household={hhContext}
          availableHouseholds={availableContexts}
          onSelectHousehold={handleSelectHousehold}
          currentUser={userContext}
          members={householdMembers}
          onSignOut={handleSignOut}
        />
      )
    }

    if (currentPath === '/assistant' || currentPath === '/assistant/conversation') {
      return (
        <AssistantPage
          onNavigate={handleNavigate}
          household={hhContext}
          availableHouseholds={availableContexts}
          onSelectHousehold={handleSelectHousehold}
          currentUser={userContext}
          onSignOut={handleSignOut}
          isFixture={false}
        />
      )
    }

    if (currentPath === '/assistant/tools') {
      return (
        <HouseholdShell
          household={hhContext}
          availableHouseholds={availableContexts}
          onSelectHousehold={handleSelectHousehold}
          currentUser={userContext}
          members={householdMembers}
          onNavigate={handleNavigate}
          onSignOut={handleSignOut}
          activeNav="assistant"
        >
          <TypedAssistantSection
            householdId={activeHousehold.id}
            householdTimezone={activeHousehold.timezone}
            householdName={activeHousehold.name}
          />
        </HouseholdShell>
      )
    }

    if (currentPath === '/planner' || currentPath === '/activities') {
      return (
        <PlannerPage
          onNavigate={handleNavigate}
          household={hhContext}
          availableHouseholds={availableContexts}
          onSelectHousehold={handleSelectHousehold}
          currentUser={userContext}
          members={householdMembers}
          onSignOut={handleSignOut}
          isFixture={false}
        />
      )
    }

    if (currentPath === '/journeys') {
      return (
        <JourneysPage
          onNavigate={handleNavigate}
          household={hhContext}
          availableHouseholds={availableContexts}
          onSelectHousehold={handleSelectHousehold}
          currentUser={userContext}
          members={householdMembers}
          onSignOut={handleSignOut}
          isFixture={false}
        />
      )
    }

    if (currentPath === '/home-air') {
      return (
        <HomeAirPage
          onNavigate={handleNavigate}
          household={hhContext}
          availableHouseholds={availableContexts}
          onSelectHousehold={handleSelectHousehold}
          currentUser={userContext}
          members={householdMembers}
          onSignOut={handleSignOut}
          isFixture={false}
        />
      )
    }

    if (role === 'administrator') {
      const adminData: HouseholdAdminViewModel = {
        household: {
          id: activeHousehold.id,
          name: activeHousehold.name,
          timezone: activeHousehold.timezone,
          createdAt: activeHousehold.created_at,
        },
        currentUser: {
          id: userContext.id,
          displayName: userContext.displayName,
          role: 'administrator',
        },
        members: householdMembers.map((m) => ({
          id: m.user_id,
          displayName: m.display_name,
          role: m.role,
          isCurrentUser: m.is_current_user,
          status: 'active',
        })),
      }

      return (
        <AdminDashboardPage
          onNavigate={handleNavigate}
          data={adminData}
          availableHouseholds={availableContexts}
          onSelectHousehold={handleSelectHousehold}
          onMembersChanged={() => refreshHouseholdContext(activeHousehold.id)}
          onHouseholdLeaveSuccess={async () => {
            await refreshHouseholdContext()
            handleNavigate('/onboarding/household')
          }}
          onSignOut={handleSignOut}
          isFixture={false}
        />
      )
    }

    const memberData: HouseholdMemberViewModel = {
      household: {
        id: activeHousehold.id,
        name: activeHousehold.name,
        timezone: activeHousehold.timezone,
        createdAt: activeHousehold.created_at,
      },
      currentUser: {
        id: userContext.id,
        displayName: userContext.displayName,
        role: 'member',
      },
      members: householdMembers.map((m) => ({
        id: m.user_id,
        displayName: m.display_name,
        role: m.role,
        isCurrentUser: m.is_current_user,
        status: 'active',
      })),
    }

    return (
      <MemberDashboardPage
        onNavigate={handleNavigate}
        data={memberData}
        availableHouseholds={availableContexts}
        onSelectHousehold={handleSelectHousehold}
        onHouseholdLeaveSuccess={async () => {
          await refreshHouseholdContext()
          handleNavigate('/onboarding/household')
        }}
        onSignOut={handleSignOut}
        isFixture={false}
      />
    )
  }

  return <LandingPage onNavigate={handleNavigate} isLoggedIn={Boolean(currentUser)} />
}
