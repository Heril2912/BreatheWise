import '../login/LoginPage.css'
import './Onboarding.css'

interface OnboardingChoicePageProps {
  onNavigate: (route: string) => void
}

export function OnboardingChoicePage({ onNavigate }: OnboardingChoicePageProps) {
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
            <h2 className="form-title">Bring your household together</h2>
            <p className="form-subtitle">
              Create a shared space for your household, or join one you’ve been invited to.
            </p>
          </div>

          <div className="onboarding-info-banner">
            Each adult uses their own account. Sharing preferences are managed separately.
          </div>

          <div className="choice-cards">
            {/* Create Household Card */}
            <button
              type="button"
              className="choice-card"
              onClick={() => onNavigate('/onboarding/household/create')}
            >
              <div className="choice-card-header">
                <span className="choice-card-title">Create a household</span>
                <span className="choice-card-arrow" aria-hidden="true">→</span>
              </div>
              <p className="choice-card-desc">
                Start a new household space. As creator, you’ll manage membership while each adult controls their private information.
              </p>
            </button>

            {/* Join Household Card */}
            <button
              type="button"
              className="choice-card"
              onClick={() => onNavigate('/onboarding/household/join')}
            >
              <div className="choice-card-header">
                <span className="choice-card-title">Join a household</span>
                <span className="choice-card-arrow" aria-hidden="true">→</span>
              </div>
              <p className="choice-card-desc">
                Have an invitation code? Join an existing household to coordinate schedules, journeys, and air quality actions.
              </p>
            </button>
          </div>

          <div className="form-footer">
            <button
              type="button"
              className="inline-action-btn"
              onClick={() => onNavigate('/login')}
            >
              ← Back to sign in
            </button>
          </div>
        </div>
      </main>
    </div>
  )
}
