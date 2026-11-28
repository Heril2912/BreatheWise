import type { CSSProperties } from 'react'

interface LogoProps {
  size?: number
  variant?: 'yellow' | 'mint' | 'light' | 'muted'
  showWordmark?: boolean
  className?: string
  style?: CSSProperties
}

/**
 * Reusable BreatheWise Logo — Graphite & Sunshine Yellow
 * Thin inline-SVG leaf mark with sunshine yellow accent or high-contrast light text.
 */
export function Logo({
  size = 28,
  variant = 'yellow',
  showWordmark = true,
  className = '',
  style,
}: LogoProps) {
  const iconColor =
    variant === 'yellow' || variant === 'mint'
      ? 'var(--bw-color-primary, #FFC928)'
      : variant === 'muted'
      ? 'var(--bw-color-text-muted, #B4B8B2)'
      : 'var(--bw-color-text, #F2F4F1)'

  const textColor = variant === 'muted' ? 'var(--bw-color-text-muted, #B4B8B2)' : 'var(--bw-color-text, #F2F4F1)'

  return (
    <div
      className={`bw-logo ${className}`}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '9px',
        textDecoration: 'none',
        ...style,
      }}
    >
      {/* Thin line SVG Leaf Mark */}
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke={iconColor}
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        style={{ flexShrink: 0 }}
      >
        <path d="M11 20A7 7 0 0 1 9.8 6.1C15.5 5 17 4.48 19 2c1 2 2 4.18 2 8 0 5.5-4.78 10-10 10Z" />
        <path d="M2 21c0-3 1.85-5.36 5.08-6C9.5 14.52 12 13 13 12" />
      </svg>

      {showWordmark && (
        <span
          style={{
            fontFamily: 'var(--bw-font-sans)',
            fontSize: '1.1875rem',
            fontWeight: 500,
            letterSpacing: '-0.02em',
            color: textColor,
            lineHeight: 1,
          }}
        >
          BreatheWise
        </span>
      )}
    </div>
  )
}
