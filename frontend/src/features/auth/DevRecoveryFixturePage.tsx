import { RecoveryCodePresentation } from './RecoveryCodeCard'
import '../login/LoginPage.css'

interface DevRecoveryFixturePageProps {
  onNavigate: (route: string) => void
}

// Development synthetic codes for isolated component inspection
const DEV_SYNTHETIC_CODES = [
  'BW71-K9P4-L2M8',
  'QX43-J8B1-V5W2',
  'TR89-N2C5-Y7D1',
  'ZK16-M4H8-F3E9',
  'PL52-W7Q1-S8A3',
  'GH74-B3V9-C1X5',
  'VJ31-D8F5-K2L7',
  'MC28-Y1T7-P9R4',
  'WN93-S6A2-H8J1',
  'EX67-F1L5-Q3M8',
]

export function DevRecoveryFixturePage({ onNavigate }: DevRecoveryFixturePageProps) {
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

      {/* Main Content: Recovery Code Presentation */}
      <main className="form-panel">
        <div className="form-content">
          <RecoveryCodePresentation
            codes={DEV_SYNTHETIC_CODES}
            isDevelopmentFixture={true}
            onContinue={() => onNavigate('/login')}
          />

          <div className="form-footer" style={{ marginTop: '1.25rem' }}>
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
