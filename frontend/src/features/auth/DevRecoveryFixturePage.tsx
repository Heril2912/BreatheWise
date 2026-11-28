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
          <h1 className="brand-headline">Recovery codes preview.</h1>
          <p className="brand-supporting">
            Development fixture for verifying presentation of single-use emergency keys.
          </p>
        </div>

        <footer className="brand-footer" />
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
