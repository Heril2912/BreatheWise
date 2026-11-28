import { useState, useEffect, useRef } from 'react'
import { Logo } from './Logo'
import { Button } from './Button'

interface FloatingNavbarProps {
  onNavigate: (route: string) => void
  isOverHero?: boolean
  isLoggedIn?: boolean
}

export function FloatingNavbar({
  onNavigate,
  isOverHero = false,
  isLoggedIn = false,
}: FloatingNavbarProps) {
  const [isScrolled, setIsScrolled] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const menuBtnRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const handleScroll = () => setIsScrolled(window.scrollY > 24)
    window.addEventListener('scroll', handleScroll, { passive: true })
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  useEffect(() => {
    if (!mobileMenuOpen) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMobileMenuOpen(false)
        menuBtnRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [mobileMenuOpen])

  const scrollToSection = (id: string) => {
    setMobileMenuOpen(false)
    const el = document.getElementById(id)
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' })
    }
  }

  const transparent = isOverHero && !isScrolled && !mobileMenuOpen

  return (
    <header
      className={`bw-site-header ${transparent ? 'is-over-hero' : 'is-solid'}`}
    >
      <div className="bw-site-header-inner">
        <a
          href="/"
          className="bw-site-brand"
          onClick={(e) => {
            e.preventDefault()
            setMobileMenuOpen(false)
            onNavigate('/')
          }}
          aria-label="BreatheWise Home"
        >
          <Logo size={26} variant="yellow" />
        </a>

        <nav className="bw-site-nav-links" aria-label="Primary">
          <a
            href="#features"
            onClick={(e) => {
              e.preventDefault()
              scrollToSection('features')
            }}
          >
            Features
          </a>
          <a
            href="#how-it-works"
            onClick={(e) => {
              e.preventDefault()
              scrollToSection('how-it-works')
            }}
          >
            How it works
          </a>
          <a
            href="#our-approach"
            onClick={(e) => {
              e.preventDefault()
              scrollToSection('our-approach')
            }}
          >
            Our approach
          </a>
        </nav>

        <div className="bw-site-header-actions">
          {!isLoggedIn && (
            <>
              <button
                type="button"
                className="bw-site-signin-btn"
                onClick={() => onNavigate('/login')}
              >
                Sign in
              </button>

              <Button
                variant="primary"
                size="sm"
                onClick={() => onNavigate('/register')}
              >
                Get started
              </Button>
            </>
          )}
        </div>

        <button
          ref={menuBtnRef}
          type="button"
          className="bw-site-mobile-btn"
          aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={mobileMenuOpen}
          aria-controls="bw-site-mobile-menu"
          onClick={() => setMobileMenuOpen((prev) => !prev)}
        >
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            aria-hidden="true"
          >
            {mobileMenuOpen ? (
              <>
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </>
            ) : (
              <>
                <line x1="3" y1="6" x2="21" y2="6" />
                <line x1="3" y1="12" x2="21" y2="12" />
                <line x1="3" y1="18" x2="21" y2="18" />
              </>
            )}
          </svg>
        </button>
      </div>

      {mobileMenuOpen && (
        <div id="bw-site-mobile-menu" className="bw-site-mobile-panel">
          <a
            href="#features"
            onClick={(e) => {
              e.preventDefault()
              scrollToSection('features')
            }}
          >
            Features
          </a>
          <a
            href="#how-it-works"
            onClick={(e) => {
              e.preventDefault()
              scrollToSection('how-it-works')
            }}
          >
            How it works
          </a>
          <a
            href="#our-approach"
            onClick={(e) => {
              e.preventDefault()
              scrollToSection('our-approach')
            }}
          >
            Our approach
          </a>
          <div className="bw-site-mobile-actions">
            <Button
              variant="secondary"
              fullWidth
              onClick={() => {
                setMobileMenuOpen(false)
                onNavigate(isLoggedIn ? '/dashboard' : '/login')
              }}
            >
              {isLoggedIn ? 'Workspace' : 'Sign in'}
            </Button>
            <Button
              variant="primary"
              fullWidth
              onClick={() => {
                setMobileMenuOpen(false)
                onNavigate(isLoggedIn ? '/dashboard' : '/register')
              }}
            >
              {isLoggedIn ? 'Open app' : 'Get started'}
            </Button>
          </div>
        </div>
      )}
    </header>
  )
}
