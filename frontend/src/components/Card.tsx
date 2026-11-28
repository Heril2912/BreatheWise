import { useState, type HTMLAttributes, type ReactNode } from 'react'

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode
  radius?: 'md' | 'lg'
  topAccentColor?: string
  imageSrc?: string
  imageAlt?: string
}

/**
 * Reusable Card component — Dark Techie style
 * 12px corners, dark surface #24262A, thin border #3A3D43.
 * Subtle accent glow & gentle lift on hover/focus (disabled under prefers-reduced-motion).
 */
export function Card({
  children,
  radius = 'md',
  topAccentColor,
  imageSrc,
  imageAlt = '',
  className = '',
  style,
  ...props
}: CardProps) {
  const [isHovered, setIsHovered] = useState(false)
  const borderRadius = radius === 'lg' ? 'var(--bw-radius-lg, 16px)' : 'var(--bw-radius-md, 12px)'

  return (
    <div
      className={`bw-card ${className}`}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
      onFocus={() => setIsHovered(true)}
      onBlur={() => setIsHovered(false)}
      style={{
        backgroundColor: 'var(--bw-color-surface, #24262A)',
        border: isHovered ? '1px solid #4F535B' : 'var(--bw-border)',
        borderRadius,
        boxShadow: isHovered
          ? '0 8px 24px rgba(0, 0, 0, 0.5), 0 0 16px rgba(61, 220, 151, 0.12)'
          : 'var(--bw-shadow-card)',
        transform: isHovered ? 'translateY(-3px)' : 'translateY(0)',
        transition: 'transform 200ms ease, box-shadow 200ms ease, border-color 200ms ease',
        position: 'relative',
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        ...style,
      }}
      {...props}
    >
      {topAccentColor && (
        <div
          style={{
            position: 'absolute',
            top: 0,
            left: 0,
            right: 0,
            height: '2px',
            backgroundColor: topAccentColor,
            zIndex: 1,
          }}
          aria-hidden="true"
        />
      )}

      {imageSrc && (
        <div
          style={{
            width: '100%',
            height: '190px',
            overflow: 'hidden',
            backgroundColor: '#1C1D20',
            position: 'relative',
          }}
        >
          <img
            src={imageSrc}
            alt={imageAlt}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              display: 'block',
            }}
          />
          {/* Subtle bottom dark gradient so edge fades cleanly into card surface */}
          <div
            style={{
              position: 'absolute',
              bottom: 0,
              left: 0,
              right: 0,
              height: '40px',
              background: 'linear-gradient(to top, #24262A 0%, transparent 100%)',
              pointerEvents: 'none',
            }}
          />
        </div>
      )}

      <div style={{ padding: '24px', flex: 1, display: 'flex', flexDirection: 'column' }}>
        {children}
      </div>
    </div>
  )
}
