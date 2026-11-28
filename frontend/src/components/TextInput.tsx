import { forwardRef, type InputHTMLAttributes } from 'react'

export interface TextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string | null
  helperText?: string
  fullWidth?: boolean
}

/**
 * Reusable TextInput component — Dark Techie style
 * 8px rounded corners, dark surface #24262A, subtle border #3A3D43, electric mint focus ring.
 */
export const TextInput = forwardRef<HTMLInputElement, TextInputProps>(function TextInput(
  { label, error, helperText, fullWidth = true, id, className = '', style, required, ...props },
  ref
) {
  const inputId = id || (label ? `input-${label.toLowerCase().replace(/[^a-z0-9]/g, '-')}` : undefined)
  const errorId = error && inputId ? `${inputId}-error` : undefined
  const helperId = helperText && inputId ? `${inputId}-helper` : undefined
  const describedBy = [errorId, helperId].filter(Boolean).join(' ') || undefined

  return (
    <div
      className={`bw-input-wrapper ${className}`}
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: '6px',
        width: fullWidth ? '100%' : 'auto',
        fontFamily: 'var(--bw-font-sans)',
        ...style,
      }}
    >
      <label
        htmlFor={inputId}
        style={{
          fontSize: '0.875rem',
          fontWeight: 500,
          color: 'var(--bw-color-text, #F2F4F1)',
          display: 'flex',
          alignItems: 'center',
          gap: '4px',
        }}
      >
        <span>{label}</span>
        {required && (
          <span style={{ color: 'var(--bw-color-error, #FF8A8A)' }} aria-hidden="true">
            *
          </span>
        )}
      </label>

      <input
        ref={ref}
        id={inputId}
        aria-invalid={Boolean(error)}
        aria-describedby={describedBy}
        required={required}
        style={{
          width: '100%',
          height: '44px',
          padding: '10px 14px',
          fontFamily: 'var(--bw-font-sans)',
          fontSize: '0.9375rem',
          color: 'var(--bw-color-text, #F2F4F1)',
          backgroundColor: 'var(--bw-color-surface, #24262A)',
          border: error
            ? '1px solid var(--bw-color-error, #FF8A8A)'
            : '1px solid var(--bw-color-border, #3A3D43)',
          borderRadius: 'var(--bw-radius-sm, 8px)',
          outline: 'none',
          boxShadow: 'none',
          transition:
            'border-color var(--bw-transition-base), box-shadow var(--bw-transition-base)',
        }}
        {...props}
      />

      {error ? (
        <span
          id={errorId}
          role="alert"
          style={{
            fontSize: '0.8125rem',
            color: 'var(--bw-color-error, #FF8A8A)',
            fontWeight: 500,
            fontFamily: 'var(--bw-font-mono)',
          }}
        >
          {error}
        </span>
      ) : helperText ? (
        <span
          id={helperId}
          style={{
            fontSize: '0.8125rem',
            color: 'var(--bw-color-text-muted, #B4B8B2)',
          }}
        >
          {helperText}
        </span>
      ) : null}
    </div>
  )
})
