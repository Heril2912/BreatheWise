import { useState, useId } from 'react'
import './RecoveryCodeCard.css'

export interface RecoveryCodePresentationProps {
  codes: string[]
  onContinue?: () => void
  isDevelopmentFixture?: boolean
}

export function RecoveryCodePresentation({
  codes,
  onContinue,
  isDevelopmentFixture = false,
}: RecoveryCodePresentationProps) {
  const [acknowledged, setAcknowledged] = useState(false)
  const [copyStatus, setCopyStatus] = useState<'idle' | 'success' | 'error'>('idle')
  const [downloadStatus, setDownloadStatus] = useState<'idle' | 'success' | 'error'>('idle')

  const checkboxId = useId()

  const handleCopy = async () => {
    try {
      const textToCopy = codes.join('\n')
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(textToCopy)
        setCopyStatus('success')
        setTimeout(() => setCopyStatus('idle'), 2500)
      } else {
        // Fallback for environments where clipboard API is unavailable
        const textarea = document.createElement('textarea')
        textarea.value = textToCopy
        textarea.setAttribute('readonly', '')
        textarea.style.position = 'absolute'
        textarea.style.left = '-9999px'
        document.body.appendChild(textarea)
        textarea.select()
        const successful = document.execCommand('copy')
        document.body.removeChild(textarea)
        if (successful) {
          setCopyStatus('success')
          setTimeout(() => setCopyStatus('idle'), 2500)
        } else {
          setCopyStatus('error')
        }
      }
    } catch {
      setCopyStatus('error')
    }
  }

  const handleDownload = () => {
    try {
      const header = 'BREATHEWISE RECOVERY CODES\n\n'
      const instructions =
        'Each recovery code can be used once if you forget your password.\n' +
        'Keep these codes secure. Do not share them.\n\n'
      const content = header + instructions + codes.map((c, i) => `${i + 1}. ${c}`).join('\n') + '\n'

      const blob = new Blob([content], { type: 'text/plain;charset=utf-8' })
      const objectUrl = URL.createObjectURL(blob)

      const a = document.createElement('a')
      a.href = objectUrl
      a.download = 'breathewise-recovery-codes.txt'
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)

      // Immediately revoke object URL for security
      setTimeout(() => URL.revokeObjectURL(objectUrl), 100)
      setDownloadStatus('success')
      setTimeout(() => setDownloadStatus('idle'), 2500)
    } catch {
      setDownloadStatus('error')
    }
  }

  return (
    <div className="recovery-card">
      <div className="recovery-header">
        <h2 className="recovery-title">Save your recovery codes</h2>
        <p className="recovery-desc">
          Each recovery code can be used once to recover access if you forget your password.
          Store them in a password manager or another secure offline place.
        </p>
      </div>

      {isDevelopmentFixture && (
        <div className="synthetic-banner" role="status">
          <strong>Notice:</strong> These are synthetic example codes for development inspection only.
          No real account has been created.
        </div>
      )}

      <div className="recovery-callout">
        <strong>Important:</strong> If you lose your password and all unused codes,
        self-service recovery is unavailable until another verified method is connected.
      </div>

      {/* Monospace Codes Grid */}
      <div className="codes-container" aria-label="Recovery codes list">
        <ol className="codes-grid">
          {codes.map((code, idx) => (
            <li key={code || idx} className="code-item">
              <span className="code-index" aria-hidden="true">{idx + 1}.</span>
              <span className="code-text">{code}</span>
            </li>
          ))}
        </ol>
      </div>

      {/* Copy / Download Actions */}
      <div className="recovery-actions">
        <button
          type="button"
          className="action-btn secondary-btn"
          onClick={handleCopy}
        >
          {copyStatus === 'success' ? '✓ Copied to clipboard' : 'Copy all codes'}
        </button>
        <button
          type="button"
          className="action-btn secondary-btn"
          onClick={handleDownload}
        >
          {downloadStatus === 'success' ? '✓ Downloaded file' : 'Download as text file'}
        </button>
      </div>

      {copyStatus === 'error' && (
        <div className="action-feedback error-feedback" role="alert">
          Unable to copy codes to clipboard. Please select and copy them manually.
        </div>
      )}
      {downloadStatus === 'error' && (
        <div className="action-feedback error-feedback" role="alert">
          Unable to trigger file download. Please copy codes to a secure file.
        </div>
      )}

      {/* Confirmation Checkbox */}
      <div className="acknowledgment-group">
        <label htmlFor={checkboxId} className="acknowledgment-label">
          <input
            id={checkboxId}
            type="checkbox"
            className="acknowledgment-checkbox"
            checked={acknowledged}
            onChange={(e) => setAcknowledged(e.target.checked)}
          />
          <span>I have saved my recovery codes.</span>
        </label>
        <p className="acknowledgment-hint">
          Keep these codes confidential. Household administrators cannot view or reset your recovery codes.
        </p>
      </div>

      {/* Primary Continue Action */}
      <button
        type="button"
        className="submit-btn"
        disabled={!acknowledged}
        onClick={onContinue}
      >
        Continue
      </button>
    </div>
  )
}


export { RecoveryCodePresentation as RecoveryCodeCard }
