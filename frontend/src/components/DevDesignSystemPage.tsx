import { useState } from 'react'
import { Logo } from './Logo'
import { Button } from './Button'
import { TextInput } from './TextInput'
import { PasswordInput } from './PasswordInput'
import { Card } from './Card'
import { SectionBand } from './SectionBand'
import { Footer } from './Footer'

/**
 * Development-only showcase demonstrating the Graphite, Cloud White & Sunshine Yellow design system.
 * Excluded from production builds.
 */
export function DevDesignSystemPage({ onNavigate }: { onNavigate?: (route: string) => void }) {
  const [sampleText, setSampleText] = useState('')
  const [samplePassword, setSamplePassword] = useState('')

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', backgroundColor: 'var(--bw-color-bg)' }}>
      {/* Floating Header Sample */}
      <header
        style={{
          position: 'sticky',
          top: '16px',
          zIndex: 50,
          maxWidth: '1040px',
          margin: '16px auto',
          padding: '10px 20px',
          backgroundColor: 'var(--bw-color-surface, #24262A)',
          backdropFilter: 'blur(10px)',
          WebkitBackdropFilter: 'blur(10px)',
          borderRadius: 'var(--bw-radius-pill, 9999px)',
          border: '1px solid var(--bw-color-border, #3A3D43)',
          boxShadow: 'var(--bw-shadow-floating)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          width: 'calc(100% - 32px)',
        }}
      >
        <Logo size={28} variant="yellow" />
        <span
          style={{
            fontSize: '0.8125rem',
            color: 'var(--bw-color-primary, #FFC928)',
            fontFamily: 'var(--bw-font-mono)',
            fontWeight: 500,
          }}
        >
          // GRAPHITE_YELLOW_PALETTE
        </span>
        <Button variant="primary" size="sm" showArrow>
          Get started
        </Button>
      </header>

      {/* Main Section */}
      <SectionBand>
        <div style={{ textAlign: 'center', marginBottom: '48px' }}>
          <p
            style={{
              fontSize: '0.75rem',
              fontWeight: 500,
              textTransform: 'uppercase',
              letterSpacing: '0.12em',
              fontFamily: 'var(--bw-font-mono)',
              color: 'var(--bw-color-primary, #FFC928)',
              marginBottom: '8px',
            }}
          >
            // 01 — FOUNDATION_TOKENS
          </p>
          <h1
            style={{
              fontFamily: 'var(--bw-font-sans)',
              fontWeight: 300,
              fontSize: 'clamp(2.25rem, 5vw, 3.25rem)',
              color: 'var(--bw-color-text, #F2F4F1)',
              marginBottom: '14px',
              letterSpacing: '-0.025em',
            }}
          >
            Graphite, Cloud White & Sunshine Yellow
          </h1>
          <p style={{ fontSize: '1.0625rem', color: 'var(--bw-color-text-muted, #B4B8B2)', maxWidth: '580px', margin: '0 auto', fontWeight: 400 }}>
            Deep graphite (#1C1D20), cloud white (#F2F4F1) text and light bands, sunshine yellow (#FFC928) accent only, and WCAG AA contrast compliance across all surfaces.
          </p>
        </div>

        {/* Showcase Grid */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
            gap: '24px',
            marginBottom: '40px',
          }}
        >
          {/* Card 1: Buttons */}
          <Card radius="md">
            <h2 style={{ fontSize: '1.25rem', fontWeight: 500, marginBottom: '6px' }}>Liquid Fill Buttons</h2>
            <p style={{ fontSize: '0.875rem', color: 'var(--bw-color-text-muted)', marginBottom: '18px' }}>
              Primary rest: #2C2F34 with #FFC928 border and yellow text. Secondary rest: #2C2F34 with #3A3D43 border and cloud white text. Hover / focus: liquid fill rises smoothly.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div>
                <div style={{ fontSize: '0.6875rem', color: 'var(--bw-color-primary, #FFC928)', fontFamily: 'var(--bw-font-mono)', marginBottom: '8px' }}>
                  // REST STATE (HOVER TO FILL)
                </div>
                <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
                  <Button variant="primary" showArrow>
                    Primary Yellow
                  </Button>
                  <Button variant="secondary">Secondary Liquid</Button>
                </div>
              </div>

              <div>
                <div style={{ fontSize: '0.6875rem', color: 'var(--bw-color-primary, #FFC928)', fontFamily: 'var(--bw-font-mono)', marginBottom: '8px' }}>
                  // FILLED STATE PREVIEW
                </div>
                <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
                  <Button variant="primary" showArrow forceFilled>
                    Primary Filled
                  </Button>
                  <Button variant="secondary" forceFilled>
                    Secondary Filled
                  </Button>
                </div>
              </div>

              <div
                style={{
                  padding: '12px',
                  backgroundColor: 'var(--bw-color-footer-bg, #151618)',
                  borderRadius: '8px',
                  border: '1px solid var(--bw-color-border, #3A3D43)',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '12px',
                }}
              >
                <Button variant="overlay" size="sm">
                  Overlay Glass
                </Button>
                <span style={{ fontSize: '0.75rem', color: 'var(--bw-color-text-muted, #B4B8B2)', fontFamily: 'var(--bw-font-mono)' }}>
                  glass_btn
                </span>
              </div>
            </div>
          </Card>

          {/* Card 2: Form Inputs */}
          <Card radius="md">
            <h2 style={{ fontSize: '1.25rem', fontWeight: 500, marginBottom: '6px' }}>Technical Form Inputs</h2>
            <p style={{ fontSize: '0.875rem', color: 'var(--bw-color-text-muted)', marginBottom: '18px' }}>
              8px rounded corners, graphite surface #24262A, thin line SVG eye toggle, and sunshine yellow focus ring.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <TextInput
                label="Email address"
                value={sampleText}
                onChange={(e) => setSampleText(e.target.value)}
                placeholder="household@network.local"
              />
              <PasswordInput
                label="Password key"
                value={samplePassword}
                onChange={(e) => setSamplePassword(e.target.value)}
                placeholder="••••••••••••"
              />
            </div>
          </Card>

          {/* Card 3: Color Palette & Unified Feature Badges */}
          <Card radius="md">
            <h2 style={{ fontSize: '1.25rem', fontWeight: 500, marginBottom: '6px' }}>Feature Identification</h2>
            <p style={{ fontSize: '0.875rem', color: 'var(--bw-color-text-muted)', marginBottom: '18px' }}>
              Unified palette: features distinguished by icons & structured labels rather than separate color themes.
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <div
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '8px',
                  padding: '5px 12px',
                  backgroundColor: 'rgba(255, 201, 40, 0.12)',
                  color: 'var(--bw-color-primary, #FFC928)',
                  border: '1px solid rgba(255, 201, 40, 0.3)',
                  borderRadius: 'var(--bw-radius-pill)',
                  fontSize: '0.75rem',
                  fontWeight: 500,
                  fontFamily: 'var(--bw-font-mono)',
                  width: 'fit-content',
                }}
              >
                <span>📅 Family Day Planner</span>
              </div>

              <div
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '8px',
                  padding: '5px 12px',
                  backgroundColor: 'rgba(255, 201, 40, 0.12)',
                  color: 'var(--bw-color-primary, #FFC928)',
                  border: '1px solid rgba(255, 201, 40, 0.3)',
                  borderRadius: 'var(--bw-radius-pill)',
                  fontSize: '0.75rem',
                  fontWeight: 500,
                  fontFamily: 'var(--bw-font-mono)',
                  width: 'fit-content',
                }}
              >
                <span>🚲 Sustainable Journeys</span>
              </div>

              <div
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '8px',
                  padding: '5px 12px',
                  backgroundColor: 'rgba(255, 201, 40, 0.12)',
                  color: 'var(--bw-color-primary, #FFC928)',
                  border: '1px solid rgba(255, 201, 40, 0.3)',
                  borderRadius: 'var(--bw-radius-pill)',
                  fontSize: '0.75rem',
                  fontWeight: 500,
                  fontFamily: 'var(--bw-font-mono)',
                  width: 'fit-content',
                }}
              >
                <span>🏡 Home Air Action Plan</span>
              </div>
            </div>
          </Card>
        </div>

        {/* Card Sample with Photo and Dark Gradient Fade */}
        <div style={{ maxWidth: '360px', margin: '0 auto' }}>
          <Card
            radius="md"
            imageSrc="/images/hero-city-clear.jpg"
            imageAlt="Clear city skyline"
          >
            <div
              style={{
                display: 'inline-block',
                padding: '3px 10px',
                borderRadius: '9999px',
                backgroundColor: 'rgba(255, 201, 40, 0.12)',
                color: 'var(--bw-color-primary, #FFC928)',
                border: '1px solid rgba(255, 201, 40, 0.3)',
                fontSize: '0.6875rem',
                fontWeight: 500,
                fontFamily: 'var(--bw-font-mono)',
                width: 'fit-content',
                marginBottom: '10px',
              }}
            >
              // CARD_PREVIEW
            </div>
            <h3 style={{ fontSize: '1.125rem', fontWeight: 500, marginBottom: '6px' }}>Edge-Faded Photo Card</h3>
            <p style={{ fontSize: '0.875rem', color: 'var(--bw-color-text-muted)' }}>
              Graphite surface #24262A, thin border #3A3D43, and neutral graphite gradient fading into the dark background.
            </p>
          </Card>
        </div>
      </SectionBand>

      {/* Preview of Cloud White Light Band */}
      <section
        style={{
          padding: '64px 24px',
          backgroundColor: 'var(--bw-color-light-bg, #F2F4F1)',
          color: 'var(--bw-color-light-text, #1C1D20)',
          borderTop: '1px solid var(--bw-color-light-border, #D4D7D2)',
          borderBottom: '1px solid var(--bw-color-light-border, #D4D7D2)',
        }}
      >
        <div style={{ maxWidth: '860px', margin: '0 auto', textAlign: 'center' }}>
          <div
            style={{
              display: 'inline-block',
              padding: '4px 12px',
              borderRadius: '9999px',
              backgroundColor: 'var(--bw-color-primary, #FFC928)',
              color: 'var(--bw-color-primary-text, #1C1D20)',
              fontWeight: 600,
              fontSize: '0.75rem',
              fontFamily: 'var(--bw-font-mono)',
              marginBottom: '16px',
            }}
          >
            LIGHT SECTION PREVIEW
          </div>
          <h2
            style={{
              fontSize: '2rem',
              fontWeight: 500,
              color: 'var(--bw-color-light-text, #1C1D20)',
              marginBottom: '12px',
            }}
          >
            Cloud White Section Band
          </h2>
          <p
            style={{
              fontSize: '1rem',
              color: 'var(--bw-color-light-muted, #52555A)',
              maxWidth: '560px',
              margin: '0 auto 24px',
            }}
          >
            On light surfaces, dark graphite (#1C1D20) text and muted grey (#52555A) ensure crisp 15:1 and 6.8:1 contrast. Yellow is never used as text here — only as an accent fill.
          </p>
          <div style={{ display: 'flex', justifyContent: 'center', gap: '12px' }}>
            <Button variant="primary">
              Primary on Light
            </Button>
            <Button variant="secondary">
              Secondary on Light
            </Button>
          </div>
        </div>
      </section>

      <Footer onNavigate={onNavigate} />
    </div>
  )
}
