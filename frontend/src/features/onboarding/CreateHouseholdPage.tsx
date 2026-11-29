import { useState, useRef, useEffect, type FormEvent } from 'react'
import { COMMON_TIMEZONES, getBrowserTimeZone } from '../../shared/timezones'
import { createHousehold, type HouseholdDetailResponse } from '../../api/households'
import '../login/LoginPage.css'
import './Onboarding.css'

interface CreateHouseholdPageProps {
  onNavigate: (route: string) => void
  onHouseholdCreated?: (res: HouseholdDetailResponse) => void
}

export const HOUSEHOLD_NAME_LIMIT = 120

export function CreateHouseholdPage({
  onNavigate,
  onHouseholdCreated,
}: CreateHouseholdPageProps) {
  const [householdName, setHouseholdName] = useState('')
  const [timezone, setTimezone] = useState(() => getBrowserTimeZone())

  const [nameError, setNameError] = useState<string | null>(null)
  const [timezoneError, setTimezoneError] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  // Generate an idempotency key per form session/attempt to safely retry uncertain submissions
  const [idempotencyKey] = useState(() => `hh-create-${window.crypto?.randomUUID ? window.crypto.randomUUID() : 'session'}`)
  const nameInputRef = useRef<HTMLInputElement>(null)
  const timezoneSelectRef = useRef<HTMLSelectElement>(null)

  useEffect(() => {
    document.title = 'Create household · BreatheWise'
  }, [])

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setServerError(null)

    let hasError = false
    let firstErrorField: 'name' | 'timezone' | null = null

    const trimmedName = householdName.trim()
    if (!trimmedName) {
      setNameError('Please enter a household name.')
      hasError = true
      firstErrorField = 'name'
    } else if (trimmedName.length > HOUSEHOLD_NAME_LIMIT) {
      setNameError(`Household name cannot exceed ${HOUSEHOLD_NAME_LIMIT} characters.`)
      hasError = true
      firstErrorField = 'name'
    } else {
      setNameError(null)
    }

    if (!timezone) {
      setTimezoneError('Please select a regional time zone.')
      hasError = true
      if (!firstErrorField) firstErrorField = 'timezone'
    } else {
      setTimezoneError(null)
    }

    if (hasError) {
      if (firstErrorField === 'name') nameInputRef.current?.focus()
      else if (firstErrorField === 'timezone') timezoneSelectRef.current?.focus()
      return
    }

    setIsSubmitting(true)
    try {
      const res = await createHousehold(
        { name: trimmedName, timezone },
        idempotencyKey
      )
      if (onHouseholdCreated) {
        onHouseholdCreated(res)
      } else {
        onNavigate('/dashboard')
      }
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : 'Household creation failed. Please try again.'
      setServerError(message)
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="login-container">
      {/* Brand Panel */}
      <section className="brand-panel" aria-label="BreatheWise Introduction">
        <div className="brand-media-bg">
          <img
            src="/images/hero-home-window.jpg"
            alt="Warm indoor living room with wide windows looking out into morning natural light"
          />
        </div>
        <div className="brand-media-scrim" />

        <header className="brand-top">
          <div className="brand-logo-lockup" onClick={() => onNavigate('/')} role="button" tabIndex={0} style={{ cursor: 'pointer' }} aria-label="BreatheWise Home">
            <svg
              className="brand-icon"
              width="28"
              height="28"
              viewBox="0 0 28 28"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
            >
              <path
                d="M14 3C8.5 7 5 12.5 5 17.5C5 22.5 9 26 14 26C19 26 23 22.5 23 17.5C23 12.5 19.5 7 14 3Z"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d="M14 9V23M14 14C11.5 13 8.5 14 8.5 14M14 18C16.5 17 19.5 18 19.5 18"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
              />
            </svg>
            <span className="brand-wordmark">BreatheWise</span>
          </div>
        </header>

        <div className="brand-body">
          <span className="brand-overline">Create household</span>
          <h1 className="brand-headline">
            Start your family’s space.
          </h1>
          <p className="brand-supporting">
            Each adult member controls their own account, private routes, and sharing preferences.
          </p>
        </div>

        <footer className="brand-footer">
          <span>Healthy households in changing air.</span>
        </footer>
      </section>

      {/* Main Content Area */}
      <main className="form-panel">
        <div className="form-content">
          {/* Photo banner on top */}
          <div className="onboarding-photo-banner">
            <img
              src="/images/hero-forest-light.jpg"
              alt=""
              aria-hidden="true"
              className="onboarding-banner-img"
            />
            <div className="onboarding-banner-scrim" />
            <div className="onboarding-banner-content">
              <span className="onboarding-banner-tag">Step 1</span>
              <h2 className="onboarding-banner-title">Create your household</h2>
            </div>
          </div>

          <div className="form-header" style={{ marginBottom: '1.25rem' }}>
            <p className="form-subtitle" style={{ margin: 0 }}>
              You’ll manage household membership. Each adult controls their private information.
            </p>
          </div>

          {serverError && (
            <div
              className="status-banner status-banner-error"
              role="alert"
              aria-live="polite"
              style={{ marginBottom: '1rem' }}
            >
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate>
            {/* Household Name */}
            <div className="input-group">
              <label htmlFor="household-name" className="input-label">
                Household name
              </label>
              <div className="input-wrapper">
                <input
                  ref={nameInputRef}
                  id="household-name"
                  type="text"
                  className={`text-input ${nameError ? 'has-error' : ''}`}
                  value={householdName}
                  onChange={(e) => {
                    setHouseholdName(e.target.value)
                    if (nameError) setNameError(null)
                    if (serverError) setServerError(null)
                  }}
                  placeholder="e.g. Greenwood Home, The Sharma Residence"
                  maxLength={HOUSEHOLD_NAME_LIMIT}
                  autoComplete="off"
                  aria-invalid={Boolean(nameError)}
                  aria-describedby={nameError ? 'household-name-error' : 'household-name-hint'}
                />
              </div>
              <div
                id="household-name-hint"
                style={{
                  fontSize: '0.75rem',
                  color: 'var(--bw-color-text-muted, #9AA7A0)',
                  marginTop: '0.25rem',
                }}
              >
                You can change this anytime. It does not need to be a unique public identifier.
              </div>
              {nameError && (
                <div id="household-name-error" className="input-error-msg" role="alert">
                  {nameError}
                </div>
              )}
            </div>

            {/* Time Zone */}
            <div className="input-group">
              <label htmlFor="household-timezone" className="input-label">
                Household time zone
              </label>
              <div className="input-wrapper">
                <select
                  ref={timezoneSelectRef}
                  id="household-timezone"
                  className={`select-input ${timezoneError ? 'has-error' : ''}`}
                  value={timezone}
                  onChange={(e) => {
                    setTimezone(e.target.value)
                    if (timezoneError) setTimezoneError(null)
                    if (serverError) setServerError(null)
                  }}
                  aria-invalid={Boolean(timezoneError)}
                  aria-describedby={timezoneError ? 'timezone-error' : 'timezone-hint'}
                >
                  {!COMMON_TIMEZONES.some((tz) => tz.value === timezone) && timezone && (
                    <option value={timezone}>{timezone} (Detected)</option>
                  )}
                  {COMMON_TIMEZONES.map((tz) => (
                    <option key={tz.value} value={tz.value}>
                      {tz.label}
                    </option>
                  ))}
                </select>
              </div>
              <div
                id="timezone-hint"
                style={{
                  fontSize: '0.75rem',
                  color: 'var(--bw-color-text-muted, #9AA7A0)',
                  marginTop: '0.25rem',
                }}
              >
                Used for coordinating daily routines and air quality action timing. Location permission is never requested.
              </div>
              {timezoneError && (
                <div id="timezone-error" className="input-error-msg" role="alert">
                  {timezoneError}
                </div>
              )}
            </div>

            <button
              type="submit"
              className="submit-btn"
              style={{ marginTop: '0.75rem', opacity: isSubmitting ? 0.7 : 1 }}
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Creating household...' : 'Create household'}
            </button>

            <div className="form-footer">
              <button
                type="button"
                className="inline-action-btn"
                onClick={() => onNavigate('/onboarding/household')}
              >
                ← Back to options
              </button>
            </div>
          </form>
        </div>
      </main>
    </div>
  )
}
