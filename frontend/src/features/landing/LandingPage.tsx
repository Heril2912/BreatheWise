import { useState, useEffect } from 'react'
import { FloatingNavbar } from '../../components/FloatingNavbar'
import { Button } from '../../components/Button'
import { VideoPlayer } from '../../components/VideoPlayer'
import { Footer } from '../../components/Footer'
import './LandingPage.css'

interface LandingPageProps {
  onNavigate: (route: string) => void
  isLoggedIn?: boolean
}

export function LandingPage({
  onNavigate,
  isLoggedIn = false,
}: LandingPageProps) {
  const [prefersReducedMotion, setPrefersReducedMotion] = useState(() => {
    if (typeof window === 'undefined') return false
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches
  })
  const [motionPaused, setMotionPaused] = useState(false)
  const effectivePaused = prefersReducedMotion || motionPaused

  useEffect(() => {
    document.title = 'BreatheWise — Daily planning & air quality awareness'
  }, [])

  useEffect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const onChange = (e: MediaQueryListEvent) => setPrefersReducedMotion(e.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  return (
    <div className="bw-landing-page">
      <a href="#landing-main" className="bw-skip-link">
        Skip to main content
      </a>

      <FloatingNavbar
        onNavigate={onNavigate}
        isOverHero={true}
        isLoggedIn={isLoggedIn}
      />

      <main id="landing-main">
        {/* Hero */}
        <section className="bw-hero" aria-labelledby="hero-heading">
          <div className="bw-hero-media">
            {effectivePaused ? (
              <img
                src="/images/hero-forest-light.jpg"
                alt=""
                aria-hidden="true"
              />
            ) : (
              <VideoPlayer
                src="/images/hero-forest-light.mp4"
                poster="/images/hero-forest-light.jpg"
                alt=""
                paused={effectivePaused}
                aspectRatio="auto"
                borderRadius="0px"
                className="bw-hero-video-fill"
              />
            )}
          </div>
          <div className="bw-hero-scrim" aria-hidden="true" />

          <div className="bw-landing-container bw-hero-grid" style={{ gridTemplateColumns: 'minmax(0, 660px)' }}>
            <div>
              <h1 id="hero-heading" className="bw-hero-title">
                A little planning. A better everyday.
              </h1>
              <p className="bw-hero-subtitle">
                Keep your household&apos;s daily plans and air-quality awareness together.
              </p>

              <div className="bw-hero-actions">
                <Button
                  variant="primary"
                  size="lg"
                  onClick={() => onNavigate(isLoggedIn ? '/dashboard' : '/register')}
                >
                  {isLoggedIn ? 'Open app' : 'Get started'}
                </Button>
              </div>

              <div className="bw-hero-motion-control">
                <button
                  type="button"
                  className="bw-motion-toggle-btn"
                  onClick={() => setMotionPaused((prev) => !prev)}
                  aria-pressed={motionPaused}
                >
                  {motionPaused ? 'Play hero motion' : 'Pause motion'}
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* Three brief capability summaries */}
        <section id="how-it-works" className="bw-capabilities-section" aria-label="What BreatheWise helps with">
          <div className="bw-landing-container">
            <div className="bw-features-grid">
              <div className="bw-feature-card">
                <h2 className="bw-feature-title">Daily schedule</h2>
                <p className="bw-feature-copy">
                  See everyone&apos;s day in one chronological list, with clear privacy for personal items.
                </p>
              </div>

              <div className="bw-feature-card">
                <h2 className="bw-feature-title">Voice &amp; text assistant</h2>
                <p className="bw-feature-copy">
                  Speak or type naturally to add, update, or check plans, with confirmation when you want it.
                </p>
              </div>

              <div className="bw-feature-card">
                <h2 className="bw-feature-title">Air-quality awareness</h2>
                <p className="bw-feature-copy">
                  Get clear outdoor air-quality checks before you confirm plans, matched to your household area.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* Closing CTA (only shown when signed out so there is a single Open app button) */}
        {!isLoggedIn && (
          <section className="bw-closing-cta">
            <div className="bw-landing-container bw-closing-cta-inner">
              <h2 className="bw-closing-title">Ready for a calmer household routine?</h2>
              <Button
                variant="primary"
                size="lg"
                onClick={() => onNavigate('/register')}
              >
                Get started
              </Button>
            </div>
          </section>
        )}
      </main>

      <Footer onNavigate={onNavigate} />
    </div>
  )
}
