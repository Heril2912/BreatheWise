import { useState, useRef, useEffect, type FormEvent } from 'react'
import { PASSWORD_POLICY, validatePassword, validateEmail } from '../../shared/passwordPolicy'
import { recoverUser } from '../../api/auth'
import '../login/LoginPage.css'

interface RecoverPageProps {
  onNavigate: (route: string) => void
}

export function RecoverPage({ onNavigate }: RecoverPageProps) {
  const [email, setEmail] = useState('')
  const [recoveryCode, setRecoveryCode] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')

  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)

  // Validation & server errors
  const [emailError, setEmailError] = useState<string | null>(null)
  const [codeError, setCodeError] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)
  const [confirmPasswordError, setConfirmPasswordError] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)
  const [isSuccess, setIsSuccess] = useState(false)
  const [isLoading, setIsLoading] = useState(false)

  // Element refs for accessible error focus
  const emailInputRef = useRef<HTMLInputElement>(null)
  const codeInputRef = useRef<HTMLInputElement>(null)
  const passwordInputRef = useRef<HTMLInputElement>(null)
  const confirmPasswordInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    document.title = 'Recover access · BreatheWise'
  }, [])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)

    let hasError = false
    let firstErrorField: 'email' | 'code' | 'password' | 'confirm' | null = null

    // Email validation
    if (!email.trim()) {
      setEmailError('Please enter your account email.')
      hasError = true
      firstErrorField = 'email'
    } else if (!validateEmail(email)) {
      setEmailError('Please enter a valid email address.')
      hasError = true
      firstErrorField = 'email'
    } else {
      setEmailError(null)
    }

    // Recovery Code validation
    if (!recoveryCode.trim()) {
      setCodeError('Please enter an unused recovery code.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'code'
    } else {
      setCodeError(null)
    }

    // New Password validation
    const passCheck = validatePassword(newPassword)
    if (!passCheck.valid) {
      setPasswordError(passCheck.error || 'Invalid password.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'password'
    } else {
      setPasswordError(null)
    }

    // Confirm Password validation
    if (!confirmPassword) {
      setConfirmPasswordError('Please confirm your new password.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'confirm'
    } else if (newPassword !== confirmPassword) {
      setConfirmPasswordError('Passwords do not match.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'confirm'
    } else {
      setConfirmPasswordError(null)
    }

    if (hasError) {
      if (firstErrorField === 'email') emailInputRef.current?.focus()
      else if (firstErrorField === 'code') codeInputRef.current?.focus()
      else if (firstErrorField === 'password') passwordInputRef.current?.focus()
      else if (firstErrorField === 'confirm') confirmPasswordInputRef.current?.focus()
      return
    }

    setIsLoading(true)
    try {
      await recoverUser(email.trim(), recoveryCode.trim(), newPassword)
      setIsSuccess(true)
      // Clear sensitive secrets from memory
      setNewPassword('')
      setConfirmPassword('')
      setRecoveryCode('')
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : 'Invalid recovery code or account details.'
      setServerError(message)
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
          <h1 className="brand-headline">Recover your account.</h1>
          <p className="brand-supporting">
            Reset your access credentials safely with your one-time recovery key.
          </p>
        </div>

        <footer className="brand-footer" />
      </section>

      {/* Form Panel */}
      <main className="form-panel">
        <div className="form-content">
          {isSuccess ? (
            /* Success confirmation */
            <div>
              <div className="form-header">
                <h2 className="form-title">Password reset successfully</h2>
                <p className="form-subtitle">
                  Your password has been updated. All previous sessions across all devices have been signed out.
                </p>
              </div>

              <div
                style={{
                  padding: '1rem',
                  backgroundColor: '#ecfdf5',
                  border: '1px solid #10b981',
                  borderRadius: '6px',
                  fontSize: '0.875rem',
                  lineHeight: 1.5,
                  color: '#065f46',
                  marginBottom: '1.5rem',
                }}
              >
                You can now sign in using your new password.
              </div>

              <button
                type="button"
                className="submit-btn"
                onClick={() => onNavigate(`/login?email=${encodeURIComponent(email.trim())}`)}
              >
                Sign in with new password
              </button>
            </div>
          ) : (
            /* Recovery form */
            <div>
              <div className="form-header">
                <h2 className="form-title">Recover your account</h2>
                <p className="form-subtitle">Use one of the recovery codes you saved when creating your account.</p>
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
                Resetting your password consumes one recovery code and revokes all active sessions.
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
                {/* Account Email */}
                <div className="input-group">
                  <label htmlFor="recover-email" className="input-label">
                    Account email
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={emailInputRef}
                      id="recover-email"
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
                      aria-describedby={emailError ? 'recover-email-error' : undefined}
                    />
                  </div>
                  {emailError && (
                    <div id="recover-email-error" className="input-error-msg" role="alert">
                      {emailError}
                    </div>
                  )}
                </div>

                {/* Recovery Code */}
                <div className="input-group">
                  <label htmlFor="recover-code" className="input-label">
                    Recovery code
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={codeInputRef}
                      id="recover-code"
                      type="text"
                      className={`text-input ${codeError ? 'has-error' : ''}`}
                      value={recoveryCode}
                      onChange={(e) => {
                        setRecoveryCode(e.target.value)
                        if (codeError) setCodeError(null)
                        if (serverError) setServerError(null)
                      }}
                      autoComplete="off"
                      spellCheck="false"
                      placeholder="XXXX-XXXX-XXXX-XXXX"
                      aria-invalid={Boolean(codeError)}
                      aria-describedby={codeError ? 'recover-code-error' : 'recover-code-hint'}
                    />
                  </div>
                  <div
                    id="recover-code-hint"
                    style={{
                      fontSize: '0.75rem',
                      color: 'var(--bw-color-text-muted, #9AA7A0)',
                      marginTop: '0.25rem',
                    }}
                  >
                    Each code can be used once. Once submitted, it cannot be used again.
                  </div>
                  {codeError && (
                    <div id="recover-code-error" className="input-error-msg" role="alert">
                      {codeError}
                    </div>
                  )}
                </div>

                {/* New Password */}
                <div className="input-group">
                  <label htmlFor="recover-new-password" className="input-label">
                    New password
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={passwordInputRef}
                      id="recover-new-password"
                      type={showPassword ? 'text' : 'password'}
                      className={`text-input input-has-toggle ${passwordError ? 'has-error' : ''}`}
                      value={newPassword}
                      onChange={(e) => {
                        setNewPassword(e.target.value)
                        if (passwordError) setPasswordError(null)
                        if (serverError) setServerError(null)
                      }}
                      autoComplete="new-password"
                      aria-invalid={Boolean(passwordError)}
                      aria-describedby={
                        passwordError ? 'new-password-error' : 'new-password-hint'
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
                    id="new-password-hint"
                    style={{
                      fontSize: '0.75rem',
                      color: 'var(--bw-color-text-muted, #9AA7A0)',
                      marginTop: '0.25rem',
                    }}
                  >
                    {PASSWORD_POLICY.description}
                  </div>
                  {passwordError && (
                    <div id="new-password-error" className="input-error-msg" role="alert">
                      {passwordError}
                    </div>
                  )}
                </div>

                {/* Confirm New Password */}
                <div className="input-group">
                  <label htmlFor="recover-confirm-password" className="input-label">
                    Confirm new password
                  </label>
                  <div className="input-wrapper">
                    <input
                      ref={confirmPasswordInputRef}
                      id="recover-confirm-password"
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
                      aria-describedby={confirmPasswordError ? 'confirm-password-error' : undefined}
                    />
                    <button
                      type="button"
                      className="toggle-visibility-btn"
                      onClick={() => setShowConfirmPassword((prev) => !prev)}
                      aria-label={
                        showConfirmPassword
                          ? 'Hide password confirmation'
                          : 'Show password confirmation'
                      }
                    >
                      {showConfirmPassword ? 'Hide' : 'Show'}
                    </button>
                  </div>
                  {confirmPasswordError && (
                    <div id="confirm-password-error" className="input-error-msg" role="alert">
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
                  {isLoading ? 'Resetting password...' : 'Reset password'}
                </button>

                <div
                  style={{
                    marginTop: '1.25rem',
                    padding: '0.75rem',
                    backgroundColor: 'var(--bw-color-surface, #24262A)',
                    border: '1px solid var(--bw-color-border, #3A3D43)',
                    borderRadius: '6px',
                    fontSize: '0.8125rem',
                    lineHeight: 1.45,
                    color: 'var(--bw-color-text-muted, #9AA7A0)',
                  }}
                >
                  <strong>Lost your password and all recovery codes?</strong> Self-service recovery is unavailable without a code. Household administrators cannot view or reset adult passwords.
                </div>

                <div className="form-footer">
                  <button
                    type="button"
                    className="inline-action-btn"
                    onClick={() => onNavigate('/login')}
                  >
                    Back to sign in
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
