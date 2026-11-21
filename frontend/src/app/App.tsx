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

export function App() {
  const [currentPath, setCurrentPath] = useState<string>(() => {
    return window.location.pathname || '/login'
  })

  useEffect(() => {
    const handlePopState = () => {
      setCurrentPath(window.location.pathname || '/login')
    }
    window.addEventListener('popstate', handlePopState)
    return () => window.removeEventListener('popstate', handlePopState)
  }, [])

  const handleNavigate = (to: string) => {
    window.history.pushState({}, '', to)
    setCurrentPath(to)
  }

  // Routing resolution:
  // Authentication Routes:
  if (currentPath === '/register') {
    return <RegisterPage onNavigate={handleNavigate} />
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

  // Development Fixture Routes (Excluded from production builds):
  if (import.meta.env.DEV && currentPath === '/dev-recovery-codes') {
    return <DevRecoveryFixturePage onNavigate={handleNavigate} />
  }

  if (import.meta.env.DEV && currentPath === '/dev-onboarding-fixture') {
    return <DevOnboardingFixturePage onNavigate={handleNavigate} />
  }

  // Default: / and /login
  return <LoginPage onNavigate={handleNavigate} />
}
