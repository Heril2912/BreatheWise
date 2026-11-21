import { useState, useRef, type FormEvent } from 'react'
import { COMMON_TIMEZONES, getBrowserTimeZone } from '../../shared/timezones'
import '../login/LoginPage.css'
import './Onboarding.css'

interface CreateHouseholdPageProps {
  onNavigate: (route: string) => void
}

export const HOUSEHOLD_NAME_LIMIT = 120

export function CreateHouseholdPage({ onNavigate }: CreateHouseholdPageProps) {
  const [householdName, setHouseholdName] = useState('')
  const [timezone, setTimezone] = useState(() => getBrowserTimeZone())

  const [nameError, setNameError] = useState<string | null>(null)
  const [timezoneError, setTimezoneError] = useState<string | null>(null)

  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const nameInputRef = useRef<HTMLInputElement>(null)
  const timezoneSelectRef = useRef<HTMLSelectElement>(null)

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    setStatusMessage(null)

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

    // Honest handling: Backend endpoint is not connected yet
    setStatusMessage('Household creation will be available when household setup is connected.')
  }

  return (
    <div className="login-container">
      {/* Brand Panel */}
      <section className="brand-panel" aria-label="BreatheWise Introduction">
        <header className="brand-top">
          <div className="brand-logo-lockup">
            <svg
              className="brand-icon"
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
          <h1 className="brand-headline">
            A little planning.
            <br />
            A better everyday.
          </h1>
          <p className="brand-supporting">
            Bring your household’s plans, journeys, and home-air actions together.
          </p>
        </div>

        <svg
          className="brand-art"
          viewBox="0 0 200 200"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <path
            d="M20 160C60 160 80 120 100 80C120 40 160 40 180 50"
            stroke="currentColor"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <path
            d="M30 180C70 180 95 140 115 100C135 60 165 70 190 75"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          />
          <circle cx="100" cy="80" r="4" fill="currentColor" />
          <circle cx="140" cy="50" r="3" fill="currentColor" />
        </svg>

        <footer className="brand-footer">
          <span>Healthy households in changing air.</span>
        </footer>
      </section>

      {/* Main Content Area */}
      <main className="form-panel">
        <div className="form-content">
          <div className="form-header">
            <h2 className="form-title">Create your household</h2>
            <p className="form-subtitle">
              You’ll manage household membership. Each adult controls their private information.
            </p>
          </div>

          {statusMessage && (
            <div className="status-banner status-banner-info" role="status" aria-live="polite">
              <span>{statusMessage}</span>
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
                  }}
                  placeholder="e.g. Greenwood Home, The Sharma Residence"
                  maxLength={HOUSEHOLD_NAME_LIMIT}
                  autoComplete="off"
                  aria-invalid={Boolean(nameError)}
                  aria-describedby={nameError ? 'household-name-error' : 'household-name-hint'}
                />
              </div>
              <div id="household-name-hint" style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)', marginTop: '0.25rem' }}>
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
                  }}
                  aria-invalid={Boolean(timezoneError)}
                  aria-describedby={timezoneError ? 'timezone-error' : 'timezone-hint'}
                >
                  {/* Ensure user's detected timezone appears even if not in common list */}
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
              <div id="timezone-hint" style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)', marginTop: '0.25rem' }}>
                Used for coordinating daily routines and air quality action timing. Location permission is never requested.
              </div>
              {timezoneError && (
                <div id="timezone-error" className="input-error-msg" role="alert">
                  {timezoneError}
                </div>
              )}
            </div>

            <button type="submit" className="submit-btn" style={{ marginTop: '0.75rem' }}>
              Create household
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
