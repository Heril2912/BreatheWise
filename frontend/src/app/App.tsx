import { useState, useEffect, useCallback } from 'react'
import '../styles/main.css'
import { getMe, type UserProfile } from '../api/auth'
import { LoginPage } from '../features/login/LoginPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { RecoverPage } from '../features/auth/RecoverPage'
import { DevRecoveryFixturePage } from '../features/auth/DevRecoveryFixturePage'
import { OnboardingChoicePage } from '../features/onboarding/OnboardingChoicePage'
import { CreateHouseholdPage } from '../features/onboarding/CreateHouseholdPage'
import { JoinHouseholdPage } from '../features/onboarding/JoinHouseholdPage'
import { DevOnboardingFixturePage } from '../features/onboarding/DevOnboardingFixturePage'
import { AdminDashboardPage } from '../features/household/AdminDashboardPage'
import { MemberDashboardPage } from '../features/household/MemberDashboardPage'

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

  // Check active session on initial application load
  useEffect(() => {
    let isMounted = true
    getMe()
      .then((data) => {
        if (isMounted) {
          setCurrentUser(data.user)
          setIsSessionLoading(false)
        }
      })
      .catch(() => {
        if (isMounted) {
          setCurrentUser(null)
          setIsSessionLoading(false)
        }
      })

    return () => {
      isMounted = false
    }
  }, [])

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

  const handleLoginSuccess = (user: UserProfile) => {
    setCurrentUser(user)
    // In Phase 1B, persistent household state is not yet present (Phase 1C)
    // Authenticated users land on household onboarding
    handleNavigate('/onboarding/household')
  }

  const handleRegisterSuccess = (registeredEmail: string) => {
    // User requested: redirect to /login and prefill the email
    setPrefilledEmail(registeredEmail)
    window.history.pushState({}, '', `/login?email=${encodeURIComponent(registeredEmail)}`)
    setCurrentPath('/login')
  }

  // Development-only Fixture Routes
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

  if (isSessionLoading && isProtectedRoute) {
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
        <span>Verifying secure session...</span>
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
    return <CreateHouseholdPage onNavigate={handleNavigate} />
  }

  if (currentPath === '/onboarding/household/join') {
    return <JoinHouseholdPage onNavigate={handleNavigate} />
  }

  // Live /dashboard route: If user has no active household, route to onboarding choice
  if (currentPath === '/dashboard') {
    // In dev mode only, if explicit dev fixture param or inspection is requested:
    if (import.meta.env.DEV && window.location.search.includes('fixture=1')) {
      return (
        <MemberDashboardPage
          onNavigate={handleNavigate}
          isFixture={true}
        />
      )
    }
    // Live route honest boundary: Authenticated adult without household lands on onboarding
    return <OnboardingChoicePage onNavigate={handleNavigate} />
  }

  // Direct dashboard inspection routes (dev fixture inspection)
  if (currentPath === '/household/admin') {
    if (import.meta.env.DEV) {
      return (
        <AdminDashboardPage
          onNavigate={handleNavigate}
          isFixture={true}
        />
      )
    }
    return <OnboardingChoicePage onNavigate={handleNavigate} />
  }

  if (currentPath === '/household/member') {
    if (import.meta.env.DEV) {
      return (
        <MemberDashboardPage
          onNavigate={handleNavigate}
          isFixture={true}
        />
      )
    }
    return <OnboardingChoicePage onNavigate={handleNavigate} />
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
