import { useState, useRef, useEffect, type FormEvent } from 'react'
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

  useEffect(() => {
    document.title = 'Join household · BreatheWise'
  }, [])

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
        <div className="brand-media-bg">
          <img
            src="/images/hero-home-window.jpg"
            alt="Warm indoor living room with wide windows looking out into morning natural light"
          />
        </div>
        <div className="brand-media-scrim" />

        <header className="brand-top">
          <div className="brand-logo-lockup" onClick={() => onNavigate('/')} role="button" tabIndex={0} style={{ cursor: 'pointer' }} aria-label="BreatheWise Home">
            <svg
              className="brand-icon"
              width="28"
              height="28"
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
          <span className="brand-overline">Join household</span>
          <h1 className="brand-headline">
            Connect to your shared home.
          </h1>
          <p className="brand-supporting">
            Inspect the household and role before joining. Your private calendar entries and commutes remain yours alone.
          </p>
        </div>

        <footer className="brand-footer">
          <span>Healthy households in changing air.</span>
        </footer>
      </section>

      {/* Main Content Area */}
      <main className="form-panel">
        <div className="form-content">
          {/* Photo banner on top */}
          <div className="onboarding-photo-banner">
            <img
              src="/images/hero-family-walk.jpg"
              alt=""
              aria-hidden="true"
              className="onboarding-banner-img"
            />
            <div className="onboarding-banner-scrim" />
            <div className="onboarding-banner-content">
              <span className="onboarding-banner-tag">Invitation</span>
              <h2 className="onboarding-banner-title">Join your household</h2>
            </div>
          </div>

          <div className="form-header" style={{ marginBottom: '1.25rem' }}>
            <p className="form-subtitle" style={{ margin: 0 }}>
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
                  style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #9AA7A0)', marginTop: '0.25rem' }}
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
            <div className="invitation-preview-panel" style={{ marginTop: '1rem' }}>
              <div className="invitation-preview-header">Invitation details</div>
              <div className="invitation-household-name">{reviewedData.household_name}</div>
              <div className="invitation-meta-row">
                <span>Role granted:</span>
                <strong style={{ color: '#ECF2EE' }}>
                  {reviewedData.role_offered === 'member' ? 'Adult Member' : 'Administrator'}
                </strong>
              </div>
              <div className="invitation-sharing-note">
                Joining gives you access to the shared household dashboard. Your personal schedules, routes, and health details are never exposed to other members without explicit sharing permissions.
              </div>
              <div className="invitation-button-row">
                <button
                  type="button"
                  className="action-btn primary-btn"
                  onClick={handleAccept}
                  disabled={isSubmitting}
                  style={{ flex: 1 }}
                >
                  {isSubmitting ? 'Joining...' : 'Confirm & Join'}
                </button>
                <button
                  type="button"
                  className="action-btn secondary-btn"
                  onClick={() => {
                    setReviewedData(null)
                    setActiveToken('')
                  }}
                  disabled={isSubmitting}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
