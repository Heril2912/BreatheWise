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
    document.title = 'Sign in · BreatheWise'
  }, [])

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
      {/* Left Media Panel: Full-height video with dark gradient & white typography */}
      <section className="brand-panel" aria-label="BreatheWise Introduction">
        <div className="brand-media-bg">
          <video
            src="/images/auth-morning-light.mp4"
            poster="/images/auth-morning-light.jpg"
            muted
            loop
            autoPlay
            playsInline
            aria-hidden="true"
          />
        </div>
        <div className="brand-media-scrim" />

        <header className="brand-top">
          <div className="brand-logo-lockup">
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              stroke="var(--bw-color-primary, #FFC928)"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z" />
              <path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12" />
            </svg>
            <span className="brand-wordmark" style={{ fontFamily: 'var(--bw-font-sans)', fontWeight: 500 }}>
              BreatheWise
            </span>
          </div>
        </header>

        <div className="brand-body">
          <h1 className="brand-headline">Welcome back.</h1>
          <p className="brand-supporting">
            Coordinating household routines with seasonal air quality awareness.
          </p>
        </div>

        <footer className="brand-footer" />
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
              className="status-banner status-banner-error"
              role="alert"
              aria-live="polite"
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
