import { useState, useEffect } from 'react'
import '../styles/main.css'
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

  const handleNavigate = (to: string) => {
    // If navigating with query params, parse them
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
  }

  const handleRegisterSuccess = (registeredEmail: string) => {
    setPrefilledEmail(registeredEmail)
    window.history.pushState({}, '', `/login?email=${encodeURIComponent(registeredEmail)}`)
    setCurrentPath('/login')
  }

  // Routing resolution:
  // Authentication Routes:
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

  // Household Onboarding Routes:
  if (currentPath === '/onboarding/household') {
    return <OnboardingChoicePage onNavigate={handleNavigate} />
  }

  if (currentPath === '/onboarding/household/create') {
    return <CreateHouseholdPage onNavigate={handleNavigate} />
  }

  if (currentPath === '/onboarding/household/join') {
    return <JoinHouseholdPage onNavigate={handleNavigate} />
  }

  // Household Administrator Dashboard (Phase 1A.4)
  // Direct route: /household/admin
  if (currentPath === '/household/admin') {
    return (
      <AdminDashboardPage
        onNavigate={handleNavigate}
        isFixture={import.meta.env.DEV}
      />
    )
  }

  // Adult Member Dashboard (Phase 1A.5)
  // Direct route: /household/member
  if (currentPath === '/household/member') {
    return (
      <MemberDashboardPage
        onNavigate={handleNavigate}
        isFixture={import.meta.env.DEV}
      />
    )
  }

  // Shared /dashboard Resolver Route:
  // In development, defaults to the member dashboard or admin dashboard
  if (currentPath === '/dashboard') {
    return (
      <MemberDashboardPage
        onNavigate={handleNavigate}
        isFixture={import.meta.env.DEV}
      />
    )
  }

  // Development Fixture Routes (Excluded from production builds):
  if (import.meta.env.DEV && currentPath === '/dev-recovery-codes') {
    return <DevRecoveryFixturePage onNavigate={handleNavigate} />
  }

  if (import.meta.env.DEV && currentPath === '/dev-onboarding-fixture') {
    return <DevOnboardingFixturePage onNavigate={handleNavigate} />
  }

  // Default: / and /login
  return (
    <LoginPage
      key={prefilledEmail}
      onNavigate={handleNavigate}
      initialEmail={prefilledEmail}
    />
  )
}
