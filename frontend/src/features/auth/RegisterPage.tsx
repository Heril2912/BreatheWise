import { useState, useRef, useEffect, type FormEvent } from 'react'
import { PASSWORD_POLICY, validatePassword, validateEmail } from '../../shared/passwordPolicy'
import { registerUser, acknowledgeRecoveryCodes } from '../../api/auth'
import { RecoveryCodeCard } from './RecoveryCodeCard'
import '../login/LoginPage.css'

interface RegisterPageProps {
  onNavigate: (route: string) => void
  onRegisterSuccess?: (registeredEmail: string) => void
}

export function RegisterPage({ onNavigate, onRegisterSuccess }: RegisterPageProps) {
  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)

  // Validation & server errors
  const [displayNameError, setDisplayNameError] = useState<string | null>(null)
  const [emailError, setEmailError] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)
  const [confirmPasswordError, setConfirmPasswordError] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(false)

  // Recovery codes step state
  const [issuedCodes, setIssuedCodes] = useState<string[] | null>(null)
  const [isAcknowledging, setIsAcknowledging] = useState(false)

  // Element refs for accessible error focus
  const nameInputRef = useRef<HTMLInputElement>(null)
  const emailInputRef = useRef<HTMLInputElement>(null)
  const passwordInputRef = useRef<HTMLInputElement>(null)
  const confirmPasswordInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    document.title = 'Create account · BreatheWise'
  }, [])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)

    let hasError = false
    let firstErrorField: 'name' | 'email' | 'password' | 'confirm' | null = null

    // Display Name validation
    if (!displayName.trim()) {
      setDisplayNameError('Please enter your display name.')
      hasError = true
      firstErrorField = 'name'
    } else {
      setDisplayNameError(null)
    }

    // Email validation
    if (!email.trim()) {
      setEmailError('Please enter your email address.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'email'
    } else if (!validateEmail(email)) {
      setEmailError('Please enter a valid email address.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'email'
    } else {
      setEmailError(null)
    }

    // Password validation
    const passCheck = validatePassword(password)
    if (!passCheck.valid) {
      setPasswordError(passCheck.error || 'Invalid password.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'password'
    } else {
      setPasswordError(null)
    }

    // Confirm password validation
    if (!confirmPassword) {
      setConfirmPasswordError('Please confirm your password.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'confirm'
    } else if (password !== confirmPassword) {
      setConfirmPasswordError('Passwords do not match.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'confirm'
    } else {
      setConfirmPasswordError(null)
    }

    if (hasError) {
      if (firstErrorField === 'name') nameInputRef.current?.focus()
      else if (firstErrorField === 'email') emailInputRef.current?.focus()
      else if (firstErrorField === 'password') passwordInputRef.current?.focus()
      else if (firstErrorField === 'confirm') confirmPasswordInputRef.current?.focus()
      return
    }

    setIsLoading(true)
    try {
      const res = await registerUser(displayName.trim(), email.trim(), password)
      // Transition to recovery codes presentation step
      setIssuedCodes(res.recoveryCodes)
      // Clear sensitive password inputs
      setPassword('')
      setConfirmPassword('')
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Registration failed. Please try again.'
      setServerError(message)
      if (message.toLowerCase().includes('email')) {
        emailInputRef.current?.focus()
      }
    } finally {
      setIsLoading(false)
    }
  }

  const handleAcknowledgeAndProceed = async () => {
    setIsAcknowledging(true)
    try {
      await acknowledgeRecoveryCodes()
    } catch {
      // Continue even if server acknowledge fails so user is not stuck
    } finally {
      setIsAcknowledging(false)
    }

    // Redirect to login with prefilled email
    const registeredEmail = email.trim()
    if (onRegisterSuccess) {
      onRegisterSuccess(registeredEmail)
    } else {
      onNavigate(`/login?email=${encodeURIComponent(registeredEmail)}`)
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
          <h1 className="brand-headline">Start breathing easier.</h1>
          <p className="brand-supporting">
            Set up your household space to coordinate daily routines and air-quality awareness.
          </p>
        </div>

        <footer className="brand-footer" />
      </section>

      {/* Form Panel */}
      <main className="form-panel">
        <div className="form-content">
          {issuedCodes ? (
            /* Recovery Codes Presentation Step */
            <div>
              <div className="form-header">
                <h2 className="form-title">Save your recovery codes</h2>
                <p className="form-subtitle">
                  These 10 codes are the only way to recover your account if you forget your password.
                </p>
              </div>

              <div
                style={{
                  padding: '0.75rem',
                  backgroundColor: '#fef3c7',
                  border: '1px solid #f59e0b',
                  borderRadius: '6px',
                  fontSize: '0.8125rem',
                  lineHeight: 1.45,
                  color: '#92400e',
                  marginBottom: '1.25rem',
                }}
              >
                <strong>Important:</strong> These codes are displayed once. Store them in a password manager or secure location.
              </div>

              <RecoveryCodeCard codes={issuedCodes} />

              <div style={{ marginTop: '1.5rem' }}>
                <button
                  type="button"
                  className="submit-btn"
                  onClick={handleAcknowledgeAndProceed}
                  disabled={isAcknowledging}
                >
                  {isAcknowledging ? 'Confirming...' : "I've saved my recovery codes — Continue to Sign In"}
                </button>
              </div>
            </div>
          ) : (
            /* Registration Form Step */
            <div>
              <div className="form-header">
                <h2 className="form-title">Create your account</h2>
                <p className="form-subtitle">Start bringing your household’s day together.</p>
              </div>

              <div
                style={{
                  padding: '0.625rem 0.875rem',
                  backgroundColor: 'var(--bw-color-surface-raised, #2C2F34)',
                  border: '1px solid var(--bw-color-border, #3A3D43)',
                  borderRadius: '6px',
                  fontSize: '0.8125rem',
                  lineHeight: 1.45,
                  color: 'var(--bw-color-text-muted, #9AA7A0)',
                  marginBottom: '1.25rem',
                }}
              >
                Accounts are for adult members. Children can be added later as managed profiles without separate credentials.
              </div>

              {serverError && (
                <div
                  className="status-banner status-banner-error"
                  role="alert"
                  aria-live="polite"
                  style={{ marginBottom: '1rem' }}
                >
                  <span>{serverError}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} noValidate>
                {/* Display Name */}
                <div className="input-group">
                  <label htmlFor="register-name" className="input-label">
                    Display name
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={nameInputRef}
                      id="register-name"
                      type="text"
                      className={`text-input ${displayNameError ? 'has-error' : ''}`}
                      value={displayName}
                      onChange={(e) => {
                        setDisplayName(e.target.value)
                        if (displayNameError) setDisplayNameError(null)
                        if (serverError) setServerError(null)
                      }}
                      autoComplete="name"
                      aria-invalid={Boolean(displayNameError)}
                      aria-describedby={displayNameError ? 'name-error-text' : undefined}
                    />
                  </div>
                  {displayNameError && (
                    <div id="name-error-text" className="input-error-msg" role="alert">
                      {displayNameError}
                    </div>
                  )}
                </div>

                {/* Email Address */}
                <div className="input-group">
                  <label htmlFor="register-email" className="input-label">
                    Email address
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={emailInputRef}
                      id="register-email"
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

                {/* Password */}
                <div className="input-group">
                  <label htmlFor="register-password" className="input-label">
                    Password
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={passwordInputRef}
                      id="register-password"
                      type={showPassword ? 'text' : 'password'}
                      className={`text-input input-has-toggle ${passwordError ? 'has-error' : ''}`}
                      value={password}
                      onChange={(e) => {
                        setPassword(e.target.value)
                        if (passwordError) setPasswordError(null)
                        if (serverError) setServerError(null)
                      }}
                      autoComplete="new-password"
                      aria-invalid={Boolean(passwordError)}
                      aria-describedby={
                        passwordError ? 'password-error-text' : 'password-policy-hint'
                      }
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
                  <div
                    id="password-policy-hint"
                    style={{
                      fontSize: '0.75rem',
                      color: 'var(--bw-color-text-muted, #9AA7A0)',
                      marginTop: '0.25rem',
                    }}
                  >
                    {PASSWORD_POLICY.description}
                  </div>
                  {passwordError && (
                    <div id="password-error-text" className="input-error-msg" role="alert">
                      {passwordError}
                    </div>
                  )}
                </div>

                {/* Confirm Password */}
                <div className="input-group">
                  <label htmlFor="register-confirm-password" className="input-label">
                    Confirm password
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={confirmPasswordInputRef}
                      id="register-confirm-password"
                      type={showConfirmPassword ? 'text' : 'password'}
                      className={`text-input input-has-toggle ${confirmPasswordError ? 'has-error' : ''}`}
                      value={confirmPassword}
                      onChange={(e) => {
                        setConfirmPassword(e.target.value)
                        if (confirmPasswordError) setConfirmPasswordError(null)
                        if (serverError) setServerError(null)
                      }}
                      autoComplete="new-password"
                      aria-invalid={Boolean(confirmPasswordError)}
                      aria-describedby={confirmPasswordError ? 'confirm-error-text' : undefined}
                    />
                    <button
                      type="button"
                      className="toggle-visibility-btn"
                      onClick={() => setShowConfirmPassword((prev) => !prev)}
                      aria-label={showConfirmPassword ? 'Hide password confirmation' : 'Show password confirmation'}
                    >
                      {showConfirmPassword ? 'Hide' : 'Show'}
                    </button>
                  </div>
                  {confirmPasswordError && (
                    <div id="confirm-error-text" className="input-error-msg" role="alert">
                      {confirmPasswordError}
                    </div>
                  )}
                </div>

                <button
                  type="submit"
                  className="submit-btn"
                  style={{ marginTop: '0.5rem', opacity: isLoading ? 0.7 : 1 }}
                  disabled={isLoading}
                >
                  {isLoading ? 'Creating account...' : 'Create account'}
                </button>

                <div className="form-footer">
                  <span>Already have an account?</span>
                  <button
                    type="button"
                    className="inline-action-btn"
                    onClick={() => onNavigate('/login')}
                  >
                    Sign in
                  </button>
                </div>
              </form>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
