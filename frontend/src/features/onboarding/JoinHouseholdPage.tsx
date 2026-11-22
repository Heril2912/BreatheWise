import { useState, useRef, type FormEvent } from 'react'
import '../login/LoginPage.css'
import './Onboarding.css'
import {
  reviewInvitation,
  acceptInvitation,
  type InvitationReviewResponse,
} from '../../api/households'

interface JoinHouseholdPageProps {
  onNavigate: (route: string) => void
  onJoinedSuccess?: (householdId: string) => void
}

export function JoinHouseholdPage({ onNavigate, onJoinedSuccess }: JoinHouseholdPageProps) {
  const [tokenInput, setTokenInput] = useState('')
  const [tokenError, setTokenError] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [statusType, setStatusType] = useState<'info' | 'error' | 'success'>('info')
  const [isSubmitting, setIsSubmitting] = useState(false)

  // Two-phase review flow
  const [reviewedData, setReviewedData] = useState<InvitationReviewResponse | null>(null)
  const [activeToken, setActiveToken] = useState<string>('')

  const tokenInputRef = useRef<HTMLInputElement>(null)

  const handleReview = async (e: FormEvent) => {
    e.preventDefault()
    setStatusMessage(null)

    const trimmed = tokenInput.trim()
    if (!trimmed) {
      setTokenError('Please enter an invitation code or token.')
      tokenInputRef.current?.focus()
      return
    }

    setTokenError(null)
    setIsSubmitting(true)
    try {
      const data = await reviewInvitation(trimmed)
      setReviewedData(data)
      setActiveToken(trimmed)
      setStatusType('info')
      setStatusMessage(null)
    } catch (err: unknown) {
      setReviewedData(null)
      setStatusType('error')
      setStatusMessage(
        err instanceof Error ? err.message : 'Invalid or expired invitation token.'
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleAccept = async () => {
    if (!activeToken) return
    setIsSubmitting(true)
    setStatusMessage(null)
    try {
      const result = await acceptInvitation(activeToken)
      setStatusType('success')
      if (result.already_member) {
        setStatusMessage(
          `You are already an active member of ${result.household.name}. Redirecting to your dashboard...`
        )
      } else {
        setStatusMessage(
          `Welcome to ${result.household.name}! Redirecting to your dashboard...`
        )
      }
      setTimeout(() => {
        if (onJoinedSuccess) {
          onJoinedSuccess(result.household.id)
        } else {
          onNavigate('/dashboard')
        }
      }, 1200)
    } catch (err: unknown) {
      setStatusType('error')
      setStatusMessage(
        err instanceof Error ? err.message : 'Unable to join household.'
      )
      setIsSubmitting(false)
    }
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
            <div
              className={`status-banner ${
                statusType === 'error'
                  ? 'status-banner-error'
                  : statusType === 'success'
                  ? 'status-banner-success'
                  : 'status-banner-info'
              }`}
              role="status"
              aria-live="polite"
            >
              <span>{statusMessage}</span>
            </div>
          )}

          {!reviewedData ? (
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
                    disabled={isSubmitting}
                  />
                </div>
                <div
                  id="token-hint"
                  style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)', marginTop: '0.25rem' }}
                >
                  Tokens are single-use credentials created by an active household administrator.
                </div>
                {tokenError && (
                  <div id="token-error-msg" className="input-error-msg" role="alert">
                    {tokenError}
                  </div>
                )}
              </div>

              <button
                type="submit"
                className="submit-btn"
                style={{ marginTop: '0.75rem' }}
                disabled={isSubmitting}
              >
                {isSubmitting ? 'Checking token...' : 'Review invitation'}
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
          ) : (
            <div className="invitation-review-card" style={{ marginTop: '1rem' }}>
              <div
                style={{
                  border: '1px solid var(--color-warm-border)',
                  borderRadius: '8px',
                  padding: '1.25rem',
                  backgroundColor: 'var(--color-warm-surface)',
                  marginBottom: '1.25rem',
                }}
              >
                <h3
                  style={{
                    margin: '0 0 0.5rem 0',
                    fontSize: '1.125rem',
                    color: 'var(--color-ink-primary)',
                  }}
                >
                  {reviewedData.household_name}
                </h3>
                <div style={{ fontSize: '0.875rem', color: 'var(--color-ink-secondary)', marginBottom: '0.5rem' }}>
                  Offered role:{' '}
                  <span
                    style={{
                      fontWeight: 600,
                      textTransform: 'capitalize',
                      color: 'var(--color-ink-primary)',
                    }}
                  >
                    {reviewedData.role_offered}
                  </span>
                </div>
                <div style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)' }}>
                  Expires: {new Date(reviewedData.expires_at).toLocaleDateString()}
                </div>
              </div>

              <div style={{ display: 'flex', gap: '0.75rem', flexDirection: 'column' }}>
                <button
                  type="button"
                  className="submit-btn"
                  onClick={handleAccept}
                  disabled={isSubmitting}
                >
                  {isSubmitting ? 'Joining...' : `Join ${reviewedData.household_name}`}
                </button>
                <button
                  type="button"
                  className="inline-action-btn"
                  onClick={() => {
                    setReviewedData(null)
                    setActiveToken('')
                    setStatusMessage(null)
                  }}
                  disabled={isSubmitting}
                >
                  Cancel / Enter different code
                </button>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
