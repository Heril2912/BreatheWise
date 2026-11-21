import { useState, useEffect } from 'react'
import '../styles/main.css'
import { LoginPage } from '../features/login/LoginPage'
import { RegisterPage } from '../features/auth/RegisterPage'
import { RecoverPage } from '../features/auth/RecoverPage'
import { DevRecoveryFixturePage } from '../features/auth/DevRecoveryFixturePage'

export function App() {
  const [currentPath, setCurrentPath] = useState<string>(() => {
    // Read initial path safely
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
  // / and /login -> LoginPage
  // /register -> RegisterPage
  // /recover -> RecoverPage
  // /dev-recovery-codes -> DevRecoveryFixturePage (Development fixture only)
  if (currentPath === '/register') {
    return <RegisterPage onNavigate={handleNavigate} />
  }

  if (currentPath === '/recover') {
    return <RecoverPage onNavigate={handleNavigate} />
  }

  // Development fixture route for inspecting recovery-code presentation
  // Only accessible in dev mode (import.meta.env.DEV)
  if (import.meta.env.DEV && currentPath === '/dev-recovery-codes') {
    return <DevRecoveryFixturePage onNavigate={handleNavigate} />
  }

  return <LoginPage onNavigate={handleNavigate} />
}
