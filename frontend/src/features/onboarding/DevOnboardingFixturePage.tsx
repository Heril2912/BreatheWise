import { useState } from 'react'
import '../login/LoginPage.css'
import './Onboarding.css'

interface DevOnboardingFixturePageProps {
  onNavigate: (route: string) => void
}

type FixtureState = 'review' | 'expired' | 'revoked' | 'already-member' | 'completed'

export function DevOnboardingFixturePage({ onNavigate }: DevOnboardingFixturePageProps) {
  const [fixtureState, setFixtureState] = useState<FixtureState>('review')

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
          <div className="onboarding-info-banner" role="status">
            <strong>Development Fixture:</strong> Inspecting invitation review, acceptance, and failure states with synthetic sample data. Excluded from production builds.
          </div>

          <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap', marginBottom: '1.25rem' }}>
            <button
              type="button"
              className="action-btn secondary-btn"
              onClick={() => setFixtureState('review')}
            >
              1. Review & Accept
            </button>
            <button
              type="button"
              className="action-btn secondary-btn"
              onClick={() => setFixtureState('expired')}
            >
              2. Expired
            </button>
            <button
              type="button"
              className="action-btn secondary-btn"
              onClick={() => setFixtureState('revoked')}
            >
              3. Revoked
            </button>
            <button
              type="button"
              className="action-btn secondary-btn"
              onClick={() => setFixtureState('already-member')}
            >
              4. Already Member
            </button>
          </div>

          {/* Review State */}
          {fixtureState === 'review' && (
            <div>
              <div className="form-header">
                <h2 className="form-title">Join your household</h2>
                <p className="form-subtitle">Review your invitation details before confirming.</p>
              </div>

              <div className="invitation-preview-panel">
                <div className="invitation-preview-header">Invitation details</div>
                <div className="invitation-household-name">Greenwood Residence</div>
                <div className="invitation-meta-row">
                  <span>Role offered:</span>
                  <strong>Adult Member</strong>
                </div>
                <div className="invitation-meta-row">
                  <span>Expires:</span>
                  <span>In 6 days</span>
                </div>
                <div className="invitation-sharing-note">
                  Joining coordinates schedules, journeys, and air quality recommendations. Each adult maintains control of their private information.
                </div>
              </div>

              <div className="invitation-button-row">
                <button
                  type="button"
                  className="submit-btn"
                  onClick={() => setFixtureState('completed')}
                >
                  Join household
                </button>
                <button
                  type="button"
                  className="action-btn secondary-btn"
                  style={{ height: '2.875rem', padding: '0 1.25rem' }}
                  onClick={() => onNavigate('/onboarding/household')}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          {/* Completed State */}
          {fixtureState === 'completed' && (
            <div>
              <div className="completion-panel" role="status">
                <h3 className="completion-title">You've joined Greenwood Residence</h3>
                <p className="completion-desc">
                  Your adult membership is confirmed. Household dashboard access will be connected in Phase 1A.4/1A.5.
                </p>
              </div>
              <button
                type="button"
                className="action-btn secondary-btn"
                style={{ width: '100%', height: '2.5rem' }}
                onClick={() => setFixtureState('review')}
              >
                Reset fixture
              </button>
            </div>
          )}

          {/* Expired State */}
          {fixtureState === 'expired' && (
            <div>
              <div className="form-header">
                <h2 className="form-title">Invitation expired</h2>
                <p className="form-subtitle">This invitation code is no longer active.</p>
              </div>
              <div
                style={{
                  padding: '1rem',
                  backgroundColor: '#fffbeb',
                  border: '1px solid #fde68a',
                  borderRadius: '6px',
                  color: '#92400e',
                  fontSize: '0.875rem',
                  lineHeight: 1.45,
                  marginBottom: '1.25rem',
                }}
              >
                Invitations expire after 7 days for security. Please request a new invitation link or code from your household administrator.
              </div>
              <button
                type="button"
                className="submit-btn"
                onClick={() => onNavigate('/onboarding/household/join')}
              >
                Try another code
              </button>
            </div>
          )}

          {/* Revoked State */}
          {fixtureState === 'revoked' && (
            <div>
              <div className="form-header">
                <h2 className="form-title">Invitation unavailable</h2>
                <p className="form-subtitle">This invitation has been revoked or is no longer valid.</p>
              </div>
              <div
                style={{
                  padding: '1rem',
                  backgroundColor: 'var(--color-error-bg)',
                  border: '1px solid var(--color-error-border)',
                  borderRadius: '6px',
                  color: 'var(--color-error-text)',
                  fontSize: '0.875rem',
                  lineHeight: 1.45,
                  marginBottom: '1.25rem',
                }}
              >
                The household administrator may have canceled this invitation or generated a newer one. Check with them for an updated code.
              </div>
              <button
                type="button"
                className="submit-btn"
                onClick={() => onNavigate('/onboarding/household/join')}
              >
                Try another code
              </button>
            </div>
          )}

          {/* Already Member State */}
          {fixtureState === 'already-member' && (
            <div>
              <div className="form-header">
                <h2 className="form-title">Already a member</h2>
                <p className="form-subtitle">You are already an active member of this household.</p>
              </div>
              <div
                style={{
                  padding: '1rem',
                  backgroundColor: 'var(--color-info-bg)',
                  border: '1px solid var(--color-info-border)',
                  borderRadius: '6px',
                  color: 'var(--color-info-text)',
                  fontSize: '0.875rem',
                  lineHeight: 1.45,
                  marginBottom: '1.25rem',
                }}
              >
                Your account is already participating in Greenwood Residence. No additional action is needed.
              </div>
              <button
                type="button"
                className="submit-btn"
                onClick={() => onNavigate('/onboarding/household')}
              >
                Return to options
              </button>
            </div>
          )}

          <div className="form-footer" style={{ marginTop: '1.5rem' }}>
            <button
              type="button"
              className="inline-action-btn"
              onClick={() => onNavigate('/onboarding/household')}
            >
              ← Back to household options
            </button>
          </div>
        </div>
      </main>
    </div>
  )
}
