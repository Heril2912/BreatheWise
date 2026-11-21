import { useState, useRef, useEffect, type FormEvent } from 'react'
import { loginUser, type UserProfile } from '../../api/auth'
import './LoginPage.css'

interface LoginPageProps {
  onNavigate: (route: string) => void
  onLoginSuccess?: (user: UserProfile) => void
  initialEmail?: string
}

export function LoginPage({ onNavigate, onLoginSuccess, initialEmail = '' }: LoginPageProps) {
  const [email, setEmail] = useState(initialEmail)
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [isLoading, setIsLoading] = useState(false)

  // Validation & server errors
  const [emailError, setEmailError] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)

  // Element refs for accessible error focus
  const emailInputRef = useRef<HTMLInputElement>(null)
  const passwordInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (initialEmail && passwordInputRef.current) {
      passwordInputRef.current.focus()
    }
  }, [initialEmail])

  const validateEmail = (val: string): boolean => {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val.trim())
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)

    let hasError = false
    let firstErrorField: 'email' | 'password' | null = null

    // Email validation
    if (!email.trim()) {
      setEmailError('Please enter your email address.')
      hasError = true
      firstErrorField = 'email'
    } else if (!validateEmail(email)) {
      setEmailError('Please enter a valid email address.')
      hasError = true
      firstErrorField = 'email'
    } else {
      setEmailError(null)
    }

    // Password validation
    if (!password) {
      setPasswordError('Please enter your password.')
      hasError = true
      if (!firstErrorField) {
        firstErrorField = 'password'
      }
    } else {
      setPasswordError(null)
    }

    if (hasError) {
      if (firstErrorField === 'email') {
        emailInputRef.current?.focus()
      } else if (firstErrorField === 'password') {
        passwordInputRef.current?.focus()
      }
      return
    }

    setIsLoading(true)
    try {
      const response = await loginUser(email.trim(), password)
      setPassword('')
      if (onLoginSuccess) {
        onLoginSuccess(response.user)
      } else {
        onNavigate('/onboarding/household')
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Invalid email or password.'
      setServerError(message)
      passwordInputRef.current?.focus()
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="login-container">
      {/* Editorial / Brand Panel */}
      <section className="brand-panel" aria-label="BreatheWise Introduction">
        <header className="brand-top">
          <div className="brand-logo-lockup">
            <svg
              className="brand-icon"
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
            <span className="brand-wordmark">BreatheWise</span>
          </div>
        </header>

        <div className="brand-body">
          <h1 className="brand-headline">
            A little planning.
            <br />
            A better everyday.
          </h1>
          <p className="brand-supporting">
            Bring your household’s plans, journeys, and home-air actions together.
          </p>
        </div>

        <svg
          className="brand-art"
          viewBox="0 0 200 200"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <path
            d="M20 160C60 160 80 120 100 80C120 40 160 40 180 50"
            stroke="currentColor"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <path
            d="M30 180C70 180 95 140 115 100C135 60 165 70 190 75"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          />
          <circle cx="100" cy="80" r="4" fill="currentColor" />
          <circle cx="140" cy="50" r="3" fill="currentColor" />
        </svg>

        <footer className="brand-footer">
          <span>Healthy households in changing air.</span>
        </footer>
      </section>

      {/* Form Area */}
      <main className="form-panel">
        <div className="form-content">
          <div className="form-header">
            <h2 className="form-title">Welcome back</h2>
            <p className="form-subtitle">Sign in to your BreatheWise account.</p>
          </div>

          {/* Server Error Notice */}
          {serverError && (
            <div
              className="status-banner status-banner-notice"
              role="alert"
              aria-live="polite"
              style={{
                backgroundColor: '#fef2f2',
                borderColor: '#fca5a5',
                color: '#991b1b',
              }}
            >
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate>
            {/* Email Field */}
            <div className="input-group">
              <label htmlFor="login-email" className="input-label">
                Email address
              </label>
              <div className="input-wrapper">
                <input
                  ref={emailInputRef}
                  id="login-email"
                  type="email"
                  className={`text-input ${emailError ? 'has-error' : ''}`}
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value)
                    if (emailError) setEmailError(null)
                    if (serverError) setServerError(null)
                  }}
                  autoComplete="username"
                  aria-invalid={Boolean(emailError)}
                  aria-describedby={emailError ? 'email-error-text' : undefined}
                />
              </div>
              {emailError && (
                <div id="email-error-text" className="input-error-msg" role="alert">
                  {emailError}
                </div>
              )}
            </div>

            {/* Password Field */}
            <div className="input-group">
              <label htmlFor="login-password" className="input-label">
                Password
              </label>
              <div className="input-wrapper">
                <input
                  ref={passwordInputRef}
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  className={`text-input input-has-toggle ${passwordError ? 'has-error' : ''}`}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value)
                    if (passwordError) setPasswordError(null)
                    if (serverError) setServerError(null)
                  }}
                  autoComplete="current-password"
                  aria-invalid={Boolean(passwordError)}
                  aria-describedby={passwordError ? 'password-error-text' : undefined}
                />
                <button
                  type="button"
                  className="toggle-visibility-btn"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
              {passwordError && (
                <div id="password-error-text" className="input-error-msg" role="alert">
                  {passwordError}
                </div>
              )}
            </div>

            {/* Forgot Password Link */}
            <div className="forgot-password-row">
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => onNavigate('/recover')}
              >
                Forgot password?
              </button>
            </div>

            {/* Primary Sign In Button */}
            <button
              type="submit"
              className="submit-btn"
              disabled={isLoading}
              style={{ opacity: isLoading ? 0.7 : 1 }}
            >
              {isLoading ? 'Signing in...' : 'Sign in'}
            </button>

            {/* Bottom Secondary Action: Create Account */}
            <div className="form-footer">
              <span>New to BreatheWise?</span>
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => onNavigate('/register')}
              >
                Create an account
              </button>
            </div>
          </form>
        </div>
      </main>
    </div>
  )
}
