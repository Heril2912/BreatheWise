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
        <div className="brand-media-bg">
          <img
            src="/images/hero-home-window.jpg"
            alt="Warm indoor living room with wide windows looking out into morning natural light"
          />
        </div>
        <div className="brand-media-scrim" />

        <header className="brand-top">
          <div className="brand-logo-lockup" onClick={() => onNavigate('/')} role="button" tabIndex={0} style={{ cursor: 'pointer' }}>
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
          <span className="brand-overline">Fixture inspection</span>
          <h1 className="brand-headline">
            Synthetic Onboarding Fixtures
          </h1>
          <p className="brand-supporting">
            Inspect invitation review, acceptance, and failure states with mock data.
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
              <span className="onboarding-banner-tag">Dev fixture</span>
              <h2 className="onboarding-banner-title">Join flow testing</h2>
            </div>
          </div>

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
            <button
              type="button"
              className="action-btn secondary-btn"
              onClick={() => setFixtureState('completed')}
            >
              5. Completed
            </button>
          </div>

          {fixtureState === 'review' && (
            <div className="invitation-preview-panel">
              <div className="invitation-preview-header">Invitation details</div>
              <div className="invitation-household-name">Highland Green Residence</div>
              <div className="invitation-meta-row">
                <span>Role granted:</span>
                <strong style={{ color: '#ECF2EE' }}>Adult Member</strong>
              </div>
              <div className="invitation-meta-row">
                <span>Timezone:</span>
                <span>America/Los_Angeles</span>
              </div>
              <div className="invitation-sharing-note">
                Joining gives you access to the shared household dashboard. Your personal schedules, routes, and health details are never exposed to other members without explicit sharing permissions.
              </div>
              <div className="invitation-button-row">
                <button
                  type="button"
                  className="action-btn primary-btn"
                  onClick={() => setFixtureState('completed')}
                  style={{ flex: 1 }}
                >
                  Confirm & Join Highland Green Residence
                </button>
              </div>
            </div>
          )}

          {fixtureState === 'expired' && (
            <div className="status-banner status-banner-error" role="alert">
              <span>This invitation token has expired. Please ask an administrator to issue a new one.</span>
            </div>
          )}

          {fixtureState === 'revoked' && (
            <div className="status-banner status-banner-error" role="alert">
              <span>This invitation token was revoked by an administrator.</span>
            </div>
          )}

          {fixtureState === 'already-member' && (
            <div className="status-banner status-banner-info" role="status">
              <span>You are already an active member of Highland Green Residence.</span>
            </div>
          )}

          {fixtureState === 'completed' && (
            <div className="completion-panel" role="status">
              <h3 className="completion-title">Welcome to Highland Green Residence!</h3>
              <p className="completion-desc">
                Your membership is now active. In live flow, you are automatically redirected to your household dashboard.
              </p>
              <div style={{ marginTop: '1rem' }}>
                <button
                  type="button"
                  className="action-btn primary-btn"
                  onClick={() => onNavigate('/household/member?fixture=1')}
                >
                  View Member Dashboard
                </button>
              </div>
            </div>
          )}

          <div className="form-footer" style={{ marginTop: '2rem' }}>
            <button
              type="button"
              className="inline-action-btn"
              onClick={() => onNavigate('/onboarding/household')}
            >
              ← Back to Onboarding Choices
            </button>
          </div>
        </div>
      </main>
    </div>
  )
}
