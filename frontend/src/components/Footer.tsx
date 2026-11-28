import { Logo } from './Logo'
import { sanitizeReturnTo } from '../shared/routing'

interface FooterProps {
  onNavigate?: (route: string) => void
  showPhotoCredits?: boolean
  isLoggedIn?: boolean
}

const currentYear = new Date().getFullYear()

/**
 * Reusable Footer component — Dark Techie style
 * Deep graphite #151618, light text #F2F4F1, muted #B4B8B2.
 */
export function Footer({ onNavigate, isLoggedIn = false }: FooterProps) {
  const handleNav = (e: React.MouseEvent, route: string) => {
    if (onNavigate) {
      e.preventDefault()
      onNavigate(route)
    }
  }

  const handleProductNav = (e: React.MouseEvent, targetPath: string) => {
    e.preventDefault()
    if (!onNavigate) return
    if (isLoggedIn) {
      onNavigate(targetPath)
    } else {
      const sanitized = sanitizeReturnTo(targetPath)
      onNavigate(`/login?returnTo=${encodeURIComponent(sanitized)}`)
    }
  }

  const linkStyle: React.CSSProperties = {
    color: 'var(--bw-color-footer-muted, #B4B8B2)',
    textDecoration: 'none',
    transition: 'color 180ms ease',
  }

  return (
    <footer
      style={{
        backgroundColor: 'var(--bw-color-footer-bg, #151618)',
        color: 'var(--bw-color-footer-text, #F2F4F1)',
        padding: '64px 24px 36px',
        fontFamily: 'var(--bw-font-sans)',
        marginTop: 'auto',
        borderTop: '1px solid var(--bw-color-border, #3A3D43)',
      }}
    >
      <div
        style={{
          maxWidth: '1120px',
          margin: '0 auto',
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
          gap: '40px',
          marginBottom: '48px',
        }}
      >
        <div>
          <Logo size={28} variant="yellow" />
          <p
            style={{
              fontSize: '0.875rem',
              lineHeight: 1.6,
              color: 'var(--bw-color-footer-muted, #B4B8B2)',
              marginTop: '16px',
              maxWidth: '300px',
            }}
          >
            A calm household approach to living with seasonal smog and urban air pollution.
          </p>
        </div>

        <div>
          <h2
            style={{
              fontSize: '0.8125rem',
              fontWeight: 600,
              textTransform: 'none',
              letterSpacing: '-0.01em',
              fontFamily: 'var(--bw-font-sans)',
              color: 'var(--bw-color-footer-text, #F2F4F1)',
              marginBottom: '16px',
            }}
          >
            Pages
          </h2>
          <ul
            style={{
              listStyle: 'none',
              padding: 0,
              margin: 0,
              display: 'flex',
              flexDirection: 'column',
              gap: '10px',
              fontSize: '0.875rem',
            }}
          >
            <li>
              <a
                href="/"
                onClick={(e) => handleNav(e, '/')}
                style={linkStyle}
                onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-text, #F2F4F1)')}
                onMouseLeave={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-muted, #B4B8B2)')}
              >
                Home
              </a>
            </li>
            <li>
              <a
                href="/login"
                onClick={(e) => handleNav(e, '/login')}
                style={linkStyle}
                onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-text, #F2F4F1)')}
                onMouseLeave={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-muted, #B4B8B2)')}
              >
                Sign in
              </a>
            </li>
            <li>
              <a
                href="/register"
                onClick={(e) => handleNav(e, '/register')}
                style={linkStyle}
                onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-text, #F2F4F1)')}
                onMouseLeave={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-muted, #B4B8B2)')}
              >
                Get started
              </a>
            </li>
          </ul>
        </div>

        <div>
          <h2
            style={{
              fontSize: '0.8125rem',
              fontWeight: 600,
              textTransform: 'none',
              letterSpacing: '-0.01em',
              fontFamily: 'var(--bw-font-sans)',
              color: 'var(--bw-color-footer-text, #F2F4F1)',
              marginBottom: '16px',
            }}
          >
            Product
          </h2>
          <ul
            style={{
              listStyle: 'none',
              padding: 0,
              margin: 0,
              display: 'flex',
              flexDirection: 'column',
              gap: '10px',
              fontSize: '0.875rem',
            }}
          >
            <li>
              <a
                href="/planner"
                onClick={(e) => handleProductNav(e, '/planner')}
                style={linkStyle}
                onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-text, #F2F4F1)')}
                onMouseLeave={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-muted, #B4B8B2)')}
              >
                Family Day Planner
              </a>
            </li>
            <li>
              <a
                href="/journeys"
                onClick={(e) => handleProductNav(e, '/journeys')}
                style={linkStyle}
                onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-text, #F2F4F1)')}
                onMouseLeave={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-muted, #B4B8B2)')}
              >
                Sustainable Journeys
              </a>
            </li>
            <li>
              <a
                href="/home-air"
                onClick={(e) => handleProductNav(e, '/home-air')}
                style={linkStyle}
                onMouseEnter={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-text, #F2F4F1)')}
                onMouseLeave={(e) => (e.currentTarget.style.color = 'var(--bw-color-footer-muted, #B4B8B2)')}
              >
                Home Air Action Plan
              </a>
            </li>
          </ul>
        </div>
      </div>

      <div
        style={{
          maxWidth: '1120px',
          margin: '0 auto',
          paddingTop: '24px',
          borderTop: '1px solid var(--bw-color-border, #3A3D43)',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          fontSize: '0.8125rem',
          color: 'var(--bw-color-footer-muted, #B4B8B2)',
          fontFamily: 'var(--bw-font-mono)',
        }}
      >
        <span>&copy; {currentYear} BreatheWise. All rights reserved.</span>
        <span>Honest household guidance</span>
      </div>
    </footer>
  )
}
