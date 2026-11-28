import type { ButtonHTMLAttributes, ReactNode } from 'react'
import './Button.css'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'overlay' | 'ghost'
  size?: 'sm' | 'md' | 'lg'
  fullWidth?: boolean
  showArrow?: boolean
  forceFilled?: boolean // Useful for static inspection / showcase
  children: ReactNode
}

/**
 * Reusable Liquid Fill Button component (v2 Flat Level Surface — Step 2F-09 Palette)
 *
 * Primary Rest state:
 * - Flat pill on raised graphite surface #2C2F34 with sunshine yellow #FFC928 label and 1px #FFC928 border.
 *
 * Secondary Rest state:
 * - Flat pill on raised graphite surface #2C2F34 with soft cloud white #F2F4F1 label and 1px #3A3D43 border.
 *
 * Hover / Focus-visible:
 * - Smooth flat liquid level rises vertically from bottom to top (320ms ease-in-out).
 * - Primary fills with solid sunshine yellow #FFC928; label turns to deep graphite #1C1D20.
 * - Secondary fills with cloud white #F2F4F1; label turns to deep graphite #1C1D20.
 *
 * Mouse leave / Blur:
 * - Drains smoothly back downward in reverse (~300ms).
 *
 * Reduced Motion:
 * - Instant color switch without vertical translation.
 */
export function Button({
  variant = 'primary',
  size = 'md',
  fullWidth = false,
  showArrow = false,
  forceFilled = false,
  children,
  className = '',
  style,
  disabled,
  ...props
}: ButtonProps) {
  const sizeStyles = {
    sm: { padding: '7px 18px', fontSize: '0.8125rem', minHeight: '34px' },
    md: { padding: '10px 24px', fontSize: '0.875rem', minHeight: '42px' },
    lg: { padding: '13px 30px', fontSize: '0.9375rem', minHeight: '48px' },
  }[size]

  const isLiquid = variant === 'primary' || variant === 'secondary'
  const variantClass = isLiquid
    ? `bw-btn-liquid-${variant}`
    : `bw-btn-${variant}`

  const content = (
    <>
      <span>{children}</span>
      {showArrow && (
        <svg
          width="13"
          height="13"
          viewBox="0 0 16 16"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M3 8h10M9 4l4 4-4 4" />
        </svg>
      )}
    </>
  )

  return (
    <button
      className={`bw-btn ${variantClass} ${forceFilled ? 'bw-btn-force-filled' : ''} ${className}`}
      disabled={disabled}
      style={{
        width: fullWidth ? '100%' : 'auto',
        ...sizeStyles,
        ...style,
      }}
      {...props}
    >
      {isLiquid ? (
        <>
          {/* Base bottom label (Light text #ECF2EE before liquid rises) */}
          <span className="bw-btn-content bw-btn-label-base">
            {content}
          </span>

          {/* Flat rising liquid sheet */}
          <span className="bw-btn-liquid-container" aria-hidden="true">
            <span
              className="bw-btn-liquid-sheet"
              style={forceFilled ? { transform: 'translateY(0%)' } : undefined}
            />
          </span>

          {/* Clipped overlay label (Dark graphite text #1C1D20 below liquid line) */}
          <span
            className="bw-btn-content bw-btn-label-clipped"
            style={forceFilled ? { clipPath: 'inset(0 0 0 0)' } : undefined}
            aria-hidden="true"
          >
            {content}
          </span>
        </>
      ) : (
        <span className="bw-btn-content">
          {content}
        </span>
      )}
    </button>
  )
}
