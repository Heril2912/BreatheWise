import { forwardRef, useState, type InputHTMLAttributes } from 'react'

export interface PasswordInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  error?: string | null
  helperText?: string
  fullWidth?: boolean
}

/**
 * Reusable PasswordInput component — Dark Techie style
 * 8px rounded corners, dark surface #24262A, label above field, electric mint focus ring.
 */
export const PasswordInput = forwardRef<HTMLInputElement, PasswordInputProps>(function PasswordInput(
  { label, error, helperText, fullWidth = true, id, className = '', style, required, ...props },
  ref
) {
  const [showPassword, setShowPassword] = useState(false)
  const inputId = id || (label ? `pwd-${label.toLowerCase().replace(/[^a-z0-9]/g, '-')}` : undefined)
  const errorId = error && inputId ? `${inputId}-error` : undefined
  const helperId = helperText && inputId ? `${inputId}-helper` : undefined
  const describedBy = [errorId, helperId].filter(Boolean).join(' ') || undefined

  return (
    <div
      className={`bw-password-wrapper ${className}`}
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

      <div style={{ position: 'relative', width: '100%' }}>
        <input
          ref={ref}
          id={inputId}
          type={showPassword ? 'text' : 'password'}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          required={required}
          style={{
            width: '100%',
            height: '44px',
            padding: '10px 42px 10px 14px',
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

        <button
          type="button"
          onClick={() => setShowPassword((prev) => !prev)}
          aria-label={showPassword ? 'Hide password' : 'Show password'}
          aria-pressed={showPassword}
          style={{
            position: 'absolute',
            right: '4px',
            top: '4px',
            bottom: '4px',
            width: '36px',
            border: 'none',
            background: 'transparent',
            color: 'var(--bw-color-text-muted, #B4B8B2)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            cursor: 'pointer',
            borderRadius: '6px',
          }}
        >
          {showPassword ? (
            /* Thin line Eye Off Icon */
            <svg
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M9.88 9.88a3 3 0 1 0 4.24 4.24" />
              <path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68" />
              <path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61" />
              <line x1="2" x2="22" y1="2" y2="22" />
            </svg>
          ) : (
            /* Thin line Eye Icon */
            <svg
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z" />
              <circle cx="12" cy="12" r="3" />
            </svg>
          )}
        </button>
      </div>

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
