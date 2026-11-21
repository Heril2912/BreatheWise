import { useState, useRef, type FormEvent } from 'react'
import '../login/LoginPage.css'
import './Onboarding.css'

interface JoinHouseholdPageProps {
  onNavigate: (route: string) => void
}

export function JoinHouseholdPage({ onNavigate }: JoinHouseholdPageProps) {
  const [tokenInput, setTokenInput] = useState('')
  const [tokenError, setTokenError] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)

  const tokenInputRef = useRef<HTMLInputElement>(null)

  const handleReview = (e: FormEvent) => {
    e.preventDefault()
    setStatusMessage(null)

    const trimmed = tokenInput.trim()
    if (!trimmed) {
      setTokenError('Please enter an invitation code or token.')
      tokenInputRef.current?.focus()
      return
    }

    setTokenError(null)
    // Honest handling: Invitation verification endpoint is not connected yet
    setStatusMessage('Invitation review will be available when household setup is connected.')
  }

  return (
    <div className="login-container">
      {/* Brand Panel */}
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

      {/* Main Content Area */}
      <main className="form-panel">
        <div className="form-content">
          <div className="form-header">
            <h2 className="form-title">Join your household</h2>
            <p className="form-subtitle">
              Enter the invitation code provided by your household administrator.
            </p>
          </div>

          <div className="onboarding-info-banner">
            Reviewing an invitation does not automatically join. You will inspect the household name and role before confirming.
          </div>

          {statusMessage && (
            <div className="status-banner status-banner-info" role="status" aria-live="polite">
              <span>{statusMessage}</span>
            </div>
          )}

          <form onSubmit={handleReview} noValidate>
            <div className="input-group">
              <label htmlFor="invitation-token" className="input-label">
                Invitation code or token
              </label>
              <div className="input-wrapper">
                <input
                  ref={tokenInputRef}
                  id="invitation-token"
                  type="text"
                  className={`text-input ${tokenError ? 'has-error' : ''}`}
                  value={tokenInput}
                  onChange={(e) => {
                    setTokenInput(e.target.value)
                    if (tokenError) setTokenError(null)
                  }}
                  placeholder="Paste invitation code here"
                  autoComplete="off"
                  spellCheck="false"
                  aria-invalid={Boolean(tokenError)}
                  aria-describedby={tokenError ? 'token-error-msg' : 'token-hint'}
                />
              </div>
              <div id="token-hint" style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)', marginTop: '0.25rem' }}>
                Tokens are single-use or time-bounded credentials created by a household administrator.
              </div>
              {tokenError && (
                <div id="token-error-msg" className="input-error-msg" role="alert">
                  {tokenError}
                </div>
              )}
            </div>

            <button type="submit" className="submit-btn" style={{ marginTop: '0.75rem' }}>
              Review invitation
            </button>

            <div className="form-footer">
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => onNavigate('/onboarding/household')}
              >
                ← Back to options
              </button>
            </div>
          </form>
        </div>
      </main>
    </div>
  )
}
