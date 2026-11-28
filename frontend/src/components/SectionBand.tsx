import type { HTMLAttributes, ReactNode } from 'react'

interface SectionBandProps extends HTMLAttributes<HTMLElement> {
  children: ReactNode
  containerMaxWidth?: string
  noPadding?: boolean
  variant?: 'surface' | 'raised' | 'bg'
}

/**
 * Reusable SectionBand component — Dark Techie style
 * Supports base #1C1D20, dark surface #24262A, or raised surface #2C2F34.
 */
export function SectionBand({
  children,
  containerMaxWidth = '1120px',
  noPadding = false,
  variant = 'bg',
  className = '',
  style,
  ...props
}: SectionBandProps) {
  const bg =
    variant === 'raised'
      ? 'var(--bw-color-surface-raised, #2C2F34)'
      : variant === 'surface'
      ? 'var(--bw-color-surface, #24262A)'
      : 'transparent'

  return (
    <section
      className={`bw-section ${className}`}
      style={{
        width: '100%',
        backgroundColor: bg,
        padding: noPadding ? 0 : '88px 24px',
        ...style,
      }}
      {...props}
    >
      <div
        style={{
          maxWidth: containerMaxWidth,
          margin: '0 auto',
          width: '100%',
        }}
      >
        {children}
      </div>
    </section>
  )
}
