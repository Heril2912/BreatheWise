import { useState, useRef, type FormEvent } from 'react'
import {
  changePassword,
  regenerateRecoveryCodes,
  logoutAllUser,
} from '../../api/auth'
import { PASSWORD_POLICY, validatePassword } from '../../shared/passwordPolicy'
import { RecoveryCodeCard } from './RecoveryCodeCard'
import '../login/LoginPage.css'

interface AccountSecurityModalProps {
  isOpen: boolean
  onClose: () => void
  onSignOutAllComplete: () => void
}

export function AccountSecurityModal({
  isOpen,
  onClose,
  onSignOutAllComplete,
}: AccountSecurityModalProps) {
  const [activeTab, setActiveTab] = useState<'password' | 'codes' | 'logoutAll'>('password')

  // Password change state
  const [currentPw, setCurrentPw] = useState('')
  const [newPw, setNewPw] = useState('')
  const [confirmNewPw, setConfirmNewPw] = useState('')
  const [pwStatus, setPwStatus] = useState<string | null>(null)
  const [pwError, setPwError] = useState<string | null>(null)
  const [isChangingPw, setIsChangingPw] = useState(false)

  // Recovery codes regenerate state
  const [regenCurrentPw, setRegenCurrentPw] = useState('')
  const [newCodes, setNewCodes] = useState<string[] | null>(null)
  const [regenError, setRegenError] = useState<string | null>(null)
  const [isRegenerating, setIsRegenerating] = useState(false)

  // Logout all state
  const [logoutAllPw, setLogoutAllPw] = useState('')
  const [logoutAllError, setLogoutAllError] = useState<string | null>(null)
  const [isLoggingOutAll, setIsLoggingOutAll] = useState(false)

  const modalRef = useRef<HTMLDivElement>(null)

  if (!isOpen) return null

  const handlePasswordChange = async (e: FormEvent) => {
    e.preventDefault()
    setPwError(null)
    setPwStatus(null)

    if (!currentPw) {
      setPwError('Please enter your current password.')
      return
    }

    const check = validatePassword(newPw)
    if (!check.valid) {
      setPwError(check.error || 'Invalid password.')
      return
    }

    if (newPw !== confirmNewPw) {
      setPwError('New passwords do not match.')
      return
    }

    setIsChangingPw(true)
    try {
      await changePassword(currentPw, newPw)
      setPwStatus('Password updated successfully. Other device sessions were revoked.')
      setCurrentPw('')
      setNewPw('')
      setConfirmNewPw('')
    } catch (err: unknown) {
      setPwError(err instanceof Error ? err.message : 'Failed to update password.')
    } finally {
      setIsChangingPw(false)
    }
  }

  const handleRegenerateCodes = async (e: FormEvent) => {
    e.preventDefault()
    setRegenError(null)

    if (!regenCurrentPw) {
      setRegenError('Please enter your current password.')
      return
    }

    setIsRegenerating(true)
    try {
      const res = await regenerateRecoveryCodes(regenCurrentPw)
      setNewCodes(res.recoveryCodes)
      setRegenCurrentPw('')
    } catch (err: unknown) {
      setRegenError(err instanceof Error ? err.message : 'Failed to regenerate codes.')
    } finally {
      setIsRegenerating(false)
    }
  }

  const handleLogoutAll = async (e: FormEvent) => {
    e.preventDefault()
    setLogoutAllError(null)

    if (!logoutAllPw) {
      setLogoutAllError('Please enter your current password.')
      return
    }

    setIsLoggingOutAll(true)
    try {
      await logoutAllUser(logoutAllPw)
      onSignOutAllComplete()
    } catch (err: unknown) {
      setLogoutAllError(err instanceof Error ? err.message : 'Failed to sign out of all devices.')
      setIsLoggingOutAll(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="security-modal-title"
      style={{
        position: 'fixed',
        inset: 0,
        backgroundColor: 'rgba(0, 0, 0, 0.4)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 1000,
        padding: '1rem',
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        ref={modalRef}
        style={{
          backgroundColor: '#fff',
          borderRadius: '8px',
          width: '100%',
          maxWidth: '540px',
          maxHeight: '90vh',
          overflowY: 'auto',
          boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1)',
          padding: '1.5rem',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
          <h2 id="security-modal-title" style={{ fontSize: '1.25rem', fontWeight: 600, margin: 0, color: 'var(--color-ink-primary)' }}>
            Account Security
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            style={{
              background: 'none',
              border: 'none',
              fontSize: '1.25rem',
              cursor: 'pointer',
              color: 'var(--color-ink-muted)',
            }}
          >
            ✕
          </button>
        </div>

        {/* Tab navigation */}
        <div style={{ display: 'flex', gap: '0.5rem', borderBottom: '1px solid var(--color-warm-border)', marginBottom: '1.25rem' }}>
          <button
            type="button"
            onClick={() => setActiveTab('password')}
            style={{
              padding: '0.5rem 0.75rem',
              background: 'none',
              border: 'none',
              borderBottom: activeTab === 'password' ? '2px solid var(--color-primary)' : '2px solid transparent',
              color: activeTab === 'password' ? 'var(--color-primary)' : 'var(--color-ink-muted)',
              fontWeight: 500,
              fontSize: '0.875rem',
              cursor: 'pointer',
            }}
          >
            Change password
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('codes')}
            style={{
              padding: '0.5rem 0.75rem',
              background: 'none',
              border: 'none',
              borderBottom: activeTab === 'codes' ? '2px solid var(--color-primary)' : '2px solid transparent',
              color: activeTab === 'codes' ? 'var(--color-primary)' : 'var(--color-ink-muted)',
              fontWeight: 500,
              fontSize: '0.875rem',
              cursor: 'pointer',
            }}
          >
            Recovery codes
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('logoutAll')}
            style={{
              padding: '0.5rem 0.75rem',
              background: 'none',
              border: 'none',
              borderBottom: activeTab === 'logoutAll' ? '2px solid var(--color-primary)' : '2px solid transparent',
              color: activeTab === 'logoutAll' ? 'var(--color-primary)' : 'var(--color-ink-muted)',
              fontWeight: 500,
              fontSize: '0.875rem',
              cursor: 'pointer',
            }}
          >
            Active sessions
          </button>
        </div>

        {/* Tab 1: Change password */}
        {activeTab === 'password' && (
          <form onSubmit={handlePasswordChange}>
            {pwStatus && (
              <div style={{ padding: '0.75rem', backgroundColor: '#ecfdf5', color: '#065f46', borderRadius: '6px', fontSize: '0.8125rem', marginBottom: '1rem' }}>
                {pwStatus}
              </div>
            )}
            {pwError && (
              <div style={{ padding: '0.75rem', backgroundColor: '#fef2f2', color: '#991b1b', borderRadius: '6px', fontSize: '0.8125rem', marginBottom: '1rem' }}>
                {pwError}
              </div>
            )}

            <div className="input-group">
              <label className="input-label" htmlFor="modal-current-pw">Current password</label>
              <input
                id="modal-current-pw"
                type="password"
                className="text-input"
                value={currentPw}
                onChange={(e) => setCurrentPw(e.target.value)}
                autoComplete="current-password"
              />
            </div>

            <div className="input-group">
              <label className="input-label" htmlFor="modal-new-pw">New password</label>
              <input
                id="modal-new-pw"
                type="password"
                className="text-input"
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                autoComplete="new-password"
              />
              <div style={{ fontSize: '0.75rem', color: 'var(--color-ink-muted)', marginTop: '0.25rem' }}>
                {PASSWORD_POLICY.description}
              </div>
            </div>

            <div className="input-group">
              <label className="input-label" htmlFor="modal-confirm-new-pw">Confirm new password</label>
              <input
                id="modal-confirm-new-pw"
                type="password"
                className="text-input"
                value={confirmNewPw}
                onChange={(e) => setConfirmNewPw(e.target.value)}
                autoComplete="new-password"
              />
            </div>

            <button type="submit" className="submit-btn" disabled={isChangingPw} style={{ marginTop: '0.5rem' }}>
              {isChangingPw ? 'Updating...' : 'Update password'}
            </button>
          </form>
        )}

        {/* Tab 2: Regenerate Recovery Codes */}
        {activeTab === 'codes' && (
          <div>
            {newCodes ? (
              <div>
                <p style={{ fontSize: '0.875rem', color: 'var(--color-ink-secondary)', marginBottom: '1rem' }}>
                  Your new recovery codes have been generated. Previous recovery codes are now invalidated.
                </p>
                <RecoveryCodeCard codes={newCodes} />
                <button
                  type="button"
                  className="submit-btn"
                  onClick={() => setNewCodes(null)}
                  style={{ marginTop: '1rem' }}
                >
                  Done
                </button>
              </div>
            ) : (
              <form onSubmit={handleRegenerateCodes}>
                <p style={{ fontSize: '0.875rem', color: 'var(--color-ink-secondary)', marginBottom: '1rem', lineHeight: 1.5 }}>
                  Regenerating recovery codes invalidates all previously issued codes. You will receive 10 new single-use codes.
                </p>

                {regenError && (
                  <div style={{ padding: '0.75rem', backgroundColor: '#fef2f2', color: '#991b1b', borderRadius: '6px', fontSize: '0.8125rem', marginBottom: '1rem' }}>
                    {regenError}
                  </div>
                )}

                <div className="input-group">
                  <label className="input-label" htmlFor="modal-regen-pw">Current password to confirm</label>
                  <input
                    id="modal-regen-pw"
                    type="password"
                    className="text-input"
                    value={regenCurrentPw}
                    onChange={(e) => setRegenCurrentPw(e.target.value)}
                    autoComplete="current-password"
                  />
                </div>

                <button type="submit" className="submit-btn" disabled={isRegenerating}>
                  {isRegenerating ? 'Generating...' : 'Regenerate recovery codes'}
                </button>
              </form>
            )}
          </div>
        )}

        {/* Tab 3: Sign Out All Devices */}
        {activeTab === 'logoutAll' && (
          <form onSubmit={handleLogoutAll}>
            <p style={{ fontSize: '0.875rem', color: 'var(--color-ink-secondary)', marginBottom: '1rem', lineHeight: 1.5 }}>
              Sign out of all active sessions across all devices and browsers. You will need to sign in again.
            </p>

            {logoutAllError && (
              <div style={{ padding: '0.75rem', backgroundColor: '#fef2f2', color: '#991b1b', borderRadius: '6px', fontSize: '0.8125rem', marginBottom: '1rem' }}>
                {logoutAllError}
              </div>
            )}

            <div className="input-group">
              <label className="input-label" htmlFor="modal-logout-all-pw">Current password to confirm</label>
              <input
                id="modal-logout-all-pw"
                type="password"
                className="text-input"
                value={logoutAllPw}
                onChange={(e) => setLogoutAllPw(e.target.value)}
                autoComplete="current-password"
              />
            </div>

            <button
              type="submit"
              className="submit-btn"
              disabled={isLoggingOutAll}
              style={{ backgroundColor: '#dc2626' }}
            >
              {isLoggingOutAll ? 'Signing out...' : 'Sign out of all devices'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
