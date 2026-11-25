import { useState, useEffect, useCallback, useRef } from 'react'
import { ConversationPage } from '../features/planner/voice/ConversationPage'
import { ActivitiesPage } from '../features/planner/ActivitiesPage'
import { TypedAssistantSection } from '../features/planner/TypedAssistantSection'
import { HouseholdShell } from '../features/household/HouseholdShell'
import '../styles/main.css'
import { getMe, type UserProfile, ApiError } from '../api/auth'
import {
  getMyHouseholds,
  getHouseholdMembers,
  type HouseholdSummary,
  type MemberDirectoryEntry,
  type HouseholdDetailResponse,
} from '../api/households'
import { LoginPage } from '../features/login/LoginPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { RecoverPage } from '../features/auth/RecoverPage'
import { DevRecoveryFixturePage } from '../features/auth/DevRecoveryFixturePage'
import { OnboardingChoicePage } from '../features/onboarding/OnboardingChoicePage'
import { CreateHouseholdPage } from '../features/onboarding/CreateHouseholdPage'
import { JoinHouseholdPage } from '../features/onboarding/JoinHouseholdPage'
import { DevOnboardingFixturePage } from '../features/onboarding/DevOnboardingFixturePage'
import { AdminDashboardPage, type HouseholdAdminViewModel } from '../features/household/AdminDashboardPage'
import { MemberDashboardPage, type HouseholdMemberViewModel } from '../features/household/MemberDashboardPage'

export function App() {
  const [currentPath, setCurrentPath] = useState<string>(() => {
    return window.location.pathname || '/login'
  })

  // Prefilled email for login, set upon successful registration
  const [prefilledEmail, setPrefilledEmail] = useState<string>(() => {
    const params = new URLSearchParams(window.location.search)
    return params.get('email') || ''
  })

  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null)
  const [isSessionLoading, setIsSessionLoading] = useState<boolean>(true)

  // Household memberships context
  const [myHouseholds, setMyHouseholds] = useState<HouseholdSummary[]>([])
  const [activeHouseholdId, setActiveHouseholdId] = useState<string | null>(null)
  const [householdMembers, setHouseholdMembers] = useState<MemberDirectoryEntry[]>([])
  const [isHouseholdLoading, setIsHouseholdLoading] = useState<boolean>(false)

  // Request generation ref to prevent stale async responses from overwriting new context
  const contextReqGen = useRef(0)
  const memberReqGen = useRef(0)

  const handleNavigate = useCallback((to: string) => {
    const [pathPart, queryPart] = to.split('?')
    if (queryPart) {
      const params = new URLSearchParams(queryPart)
      const emailParam = params.get('email')
      if (emailParam) {
        setPrefilledEmail(emailParam)
      }
    }
    window.history.pushState({}, '', to)
    setCurrentPath(pathPart)
  }, [])

  // Refresh household list and active context safely
  const refreshHouseholdContext = useCallback(async (preferredId?: string) => {
    const gen = ++contextReqGen.current
    setIsHouseholdLoading(true)
    try {
      const res = await getMyHouseholds()
      if (gen !== contextReqGen.current) return // Stale request discarded

      setMyHouseholds(res.households)
      if (res.households.length > 0) {
        // Resolve active household: preferred, or existing selected if still valid, or first one
        let selected = res.households[0]
        if (preferredId) {
          const match = res.households.find((h) => h.id === preferredId)
          if (match) selected = match
        } else if (activeHouseholdId) {
          const match = res.households.find((h) => h.id === activeHouseholdId)
          if (match) selected = match
        }
        setActiveHouseholdId(selected.id)

        // Fetch member directory for active household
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
  }, [activeHouseholdId])

  // Check active session on initial application load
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
        if (isMounted) {
          // If 401 unauthenticated, clear session; otherwise keep session error distinct
          if (err instanceof ApiError && err.status === 401) {
            setCurrentUser(null)
          } else {
            setCurrentUser(null)
          }
          setMyHouseholds([])
          setActiveHouseholdId(null)
          setHouseholdMembers([])
          setIsSessionLoading(false)
        }
      })

    return () => {
      isMounted = false
    }
  }, [refreshHouseholdContext])

  useEffect(() => {
    const handlePopState = () => {
      setCurrentPath(window.location.pathname || '/login')
      const params = new URLSearchParams(window.location.search)
      if (params.get('email')) {
        setPrefilledEmail(params.get('email') || '')
      }
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  const handleLoginSuccess = async (user: UserProfile) => {
    setCurrentUser(user)
    try {
      const res = await getMyHouseholds()
      setMyHouseholds(res.households)
      if (res.households.length > 0) {
        setActiveHouseholdId(res.households[0].id)
        const membersRes = await getHouseholdMembers(res.households[0].id)
        setHouseholdMembers(membersRes.members)
        handleNavigate('/dashboard')
      } else {
        handleNavigate('/onboarding/household')
      }
    } catch {
      handleNavigate('/onboarding/household')
    }
  }

  const handleRegisterSuccess = (registeredEmail: string) => {
    setPrefilledEmail(registeredEmail)
    window.history.pushState({}, '', `/login?email=${encodeURIComponent(registeredEmail)}`)
    setCurrentPath('/login')
  }

  const handleHouseholdCreated = async (detail: HouseholdDetailResponse) => {
    await refreshHouseholdContext(detail.household.id)
    handleNavigate('/dashboard')
  }

  const handleSelectHousehold = async (hhId: string) => {
    if (hhId === activeHouseholdId) return
    setActiveHouseholdId(hhId)
    setHouseholdMembers([]) // Clear immediately to prevent cross-household contamination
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

  // Development-only Fixture Routes (strictly excluded in production)
  if (import.meta.env.DEV && currentPath === '/dev-recovery-codes') {
    return <DevRecoveryFixturePage onNavigate={handleNavigate} />
  }

  if (import.meta.env.DEV && currentPath === '/dev-onboarding-fixture') {
    return <DevOnboardingFixturePage onNavigate={handleNavigate} />
  }

  // Authentication Routes (Public)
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

  // Loading state for protected routes while session check resolves
  const isProtectedRoute =
    currentPath.startsWith('/onboarding') ||
    currentPath.startsWith('/household') ||
    currentPath === '/dashboard'

  if ((isSessionLoading || isHouseholdLoading) && isProtectedRoute) {
    return (
      <div
        style={{
          display: 'flex',
          justifyContent: 'center',
          alignItems: 'center',
          height: '100vh',
          backgroundColor: 'var(--color-warm-surface)',
          fontFamily: 'var(--font-sans)',
          color: 'var(--color-ink-muted)',
          fontSize: '0.875rem',
        }}
      >
        <span>Verifying secure household context...</span>
      </div>
    )
  }

  // Protected route enforcement: If unauthenticated, redirect to login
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

  // Household Onboarding Routes (Authenticated)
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

  // Explicit dev fixture routes (strictly excluded in production builds)
  if (import.meta.env.DEV && window.location.search.includes('fixture=1')) {
    if (currentPath === '/household/admin') {
      return <AdminDashboardPage onNavigate={handleNavigate} isFixture={true} />
    }
    return <MemberDashboardPage onNavigate={handleNavigate} isFixture={true} />
  }

  // Active household context resolution
  const activeHousehold = myHouseholds.find((h) => h.id === activeHouseholdId)

  // Live /dashboard and /household/* resolver
  if (currentPath === '/activities' || currentPath === '/assistant/tools') {
    if (!activeHousehold || myHouseholds.length === 0) {
      return <OnboardingChoicePage onNavigate={handleNavigate} />
    }
    const availableContexts = myHouseholds.map((h) => ({
      id: h.id,
      name: h.name,
      timezone: h.timezone,
    }))
    const shellUser = {
      id: currentUser?.id || '',
      displayName: currentUser?.displayName || '',
      role: (activeHousehold.role === 'administrator' ? 'administrator' : 'member') as
        | 'administrator'
        | 'member',
    }
    return (
      <HouseholdShell
        household={{
          id: activeHousehold.id,
          name: activeHousehold.name,
          timezone: activeHousehold.timezone,
        }}
        availableHouseholds={availableContexts}
        onSelectHousehold={handleSelectHousehold}
        currentUser={shellUser}
        members={householdMembers}
        onNavigate={handleNavigate}
        activeNav={currentPath === '/activities' ? 'activities' : 'tools'}
      >
        {currentPath === '/activities' ? (
          <ActivitiesPage
            householdId={activeHousehold.id}
            householdName={activeHousehold.name}
            householdTimezone={activeHousehold.timezone}
            onOpenConversation={() => handleNavigate('/assistant/conversation')}
          />
        ) : (
          <TypedAssistantSection
            householdId={activeHousehold.id}
            householdTimezone={activeHousehold.timezone}
            householdName={activeHousehold.name}
          />
        )}
      </HouseholdShell>
    )
  }

  if (currentPath === '/assistant/conversation') {
    if (!activeHousehold || myHouseholds.length === 0) {
      return <OnboardingChoicePage onNavigate={handleNavigate} />
    }
    return (
      <ConversationPage
        householdId={activeHousehold.id}
        householdName={activeHousehold.name}
        onBack={() => handleNavigate('/dashboard')}
      />
    )
  }

  if (
    currentPath === '/dashboard' ||
    currentPath === '/household/admin' ||
    currentPath === '/household/member'
  ) {
    // If authenticated adult has no active households, redirect to onboarding
    if (!activeHousehold || myHouseholds.length === 0) {
      return <OnboardingChoicePage onNavigate={handleNavigate} />
    }

    const availableContexts = myHouseholds.map((h) => ({
      id: h.id,
      name: h.name,
      timezone: h.timezone,
    }))

    if (activeHousehold.role === 'administrator') {
      const adminData: HouseholdAdminViewModel = {
        household: {
          id: activeHousehold.id,
          name: activeHousehold.name,
          timezone: activeHousehold.timezone,
          createdAt: activeHousehold.created_at,
        },
        currentUser: {
          id: currentUser?.id || '',
          displayName: currentUser?.displayName || '',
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
          isFixture={false}
        />
      )
    } else {
      const memberData: HouseholdMemberViewModel = {
        household: {
          id: activeHousehold.id,
          name: activeHousehold.name,
          timezone: activeHousehold.timezone,
          createdAt: activeHousehold.created_at,
        },
        currentUser: {
          id: currentUser?.id || '',
          displayName: currentUser?.displayName || '',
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
          isFixture={false}
        />
      )
    }
  }

  // Default: / and /login
  return (
    <LoginPage
      key={prefilledEmail}
      onNavigate={handleNavigate}
      onLoginSuccess={handleLoginSuccess}
      initialEmail={prefilledEmail}
    />
  )
}
