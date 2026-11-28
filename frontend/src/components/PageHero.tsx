import type { ReactNode } from 'react'

interface PageHeroProps {
  headline: ReactNode
  subtitle?: ReactNode
  children?: ReactNode
}

/**
 * PageHero Component — Meadow style (Refined)
 * Fixed full-viewport background handled at landing page level.
 * Hero content container uses a subtle, local soft radial light glow directly behind
 * the typography to preserve crisp legibility without washing out the photo.
 */
export function PageHero({
  headline,
  subtitle,
  children,
}: PageHeroProps) {
  return (
    <section
      style={{
        position: 'relative',
        width: '100%',
        minHeight: '84vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '130px 24px 80px',
        backgroundColor: 'transparent',
      }}
    >
      {/* Localized soft glow directly behind text content container */}
      <div
        className="bw-animate-fade"
        style={{
          position: 'relative',
          zIndex: 2,
          maxWidth: '780px',
          margin: '0 auto',
          textAlign: 'center',
          padding: '48px 36px',
          borderRadius: '24px',
          background:
            'radial-gradient(ellipse at center, rgba(250, 247, 245, 0.88) 0%, rgba(250, 247, 245, 0.72) 55%, rgba(250, 247, 245, 0) 100%)',
          backdropFilter: 'blur(3px)',
          WebkitBackdropFilter: 'blur(3px)',
        }}
      >
        <h1
          style={{
            fontFamily: 'var(--bw-font-serif)',
            fontSize: 'clamp(2.75rem, 6vw, 4.5rem)',
            fontWeight: 400,
            lineHeight: 1.08,
            color: 'var(--bw-color-text, #2A2629)',
            marginBottom: '18px',
            letterSpacing: '-0.02em',
          }}
        >
          {headline}
        </h1>

        {subtitle && (
          <p
            style={{
              fontFamily: 'var(--bw-font-sans)',
              fontSize: 'clamp(1.05rem, 2vw, 1.25rem)',
              lineHeight: 1.6,
              color: 'var(--bw-color-text-muted, #6A6066)',
              maxWidth: '580px',
              margin: '0 auto 36px',
            }}
          >
            {subtitle}
          </p>
        )}

        {children && (
          <div
            style={{
              display: 'flex',
              gap: '14px',
              justifyContent: 'center',
              alignItems: 'center',
              flexWrap: 'wrap',
            }}
          >
            {children}
          </div>
        )}
      </div>
    </section>
  )
}
