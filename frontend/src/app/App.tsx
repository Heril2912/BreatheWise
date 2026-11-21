import { useState, useEffect, useCallback } from 'react'
import '../styles/main.css'

type CheckStatus = 'checking' | 'available' | 'unavailable'

export function App() {
  const [apiStatus, setApiStatus] = useState<CheckStatus>('checking')
  const [dbStatus, setDbStatus] = useState<CheckStatus>('checking')

  const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

  const checkHealth = useCallback(() => {
    setApiStatus('checking')
    setDbStatus('checking')

    fetch(`${apiBaseUrl}/health`)
      .then((res) => {
        if (res.ok) {
          setApiStatus('available')
        } else {
          setApiStatus('unavailable')
        }
      })
      .catch(() => {
        setApiStatus('unavailable')
      })

    fetch(`${apiBaseUrl}/health/db`)
      .then((res) => {
        if (res.ok) {
          setDbStatus('available')
        } else {
          setDbStatus('unavailable')
        }
      })
      .catch(() => {
        setDbStatus('unavailable')
      })
  }, [apiBaseUrl])

  useEffect(() => {
    let ignore = false

    fetch(`${apiBaseUrl}/health`)
      .then((res) => {
        if (!ignore) {
          setApiStatus(res.ok ? 'available' : 'unavailable')
        }
      })
      .catch(() => {
        if (!ignore) {
          setApiStatus('unavailable')
        }
      })

    fetch(`${apiBaseUrl}/health/db`)
      .then((res) => {
        if (!ignore) {
          setDbStatus(res.ok ? 'available' : 'unavailable')
        }
      })
      .catch(() => {
        if (!ignore) {
          setDbStatus('unavailable')
        }
      })

    return () => {
      ignore = true
    }
  }, [apiBaseUrl])

  return (
    <div className="container">
      <h1>BreatheWise</h1>
      <p className="subtitle">
        Respiratory wellness planning and environmental air quality intelligence.
      </p>

      <div className="status-card">
        <h2>Backend Service Status</h2>
        <div className="status-row">
          <span>API Liveness (/health):</span>
          <span className={`status-badge status-${apiStatus}`}>{apiStatus}</span>
        </div>
        <div className="status-row">
          <span>Database (/health/db):</span>
          <span className={`status-badge status-${dbStatus}`}>{dbStatus}</span>
        </div>
        <button className="refresh-button" onClick={checkHealth}>
          Refresh Status
        </button>
      </div>
    </div>
  )
}
