import { useEffect, useState } from 'react'
import { fetchActivitiesList, type SavedActivity } from '../../api/assistant'

interface HomePlanningOverviewProps {
  householdId: string
  householdTimezone: string
  onNavigate: (route: string) => void
}

export function HomePlanningOverview({
  householdId,
  householdTimezone,
  onNavigate,
}: HomePlanningOverviewProps) {
  const [preview, setPreview] = useState<SavedActivity[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const ctrl = new AbortController()
    setLoading(true)
    fetchActivitiesList(householdId, { limit: 4, offset: 0 }, ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted) setPreview(res.activities)
      })
      .catch(() => {
        // Non-blocking preview
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false)
      })
    return () => ctrl.abort()
  }, [householdId])

  return (
    <section
      aria-label="Daily planning"
      style={{
        display: 'flex',
        flexDirection: 'column',
        gap: '1rem',
        padding: '1.25rem',
        backgroundColor: '#ffffff',
        border: '1px solid #e5e1d8',
        borderRadius: '12px',
        marginBottom: '1.25rem',
      }}
    >
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: '0.75rem',
          justifyContent: 'space-between',
          alignItems: 'center',
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: '1.125rem', color: '#1c1e1d' }}>
            Daily planning
          </h2>
          <p style={{ margin: '0.25rem 0 0', fontSize: '0.9rem', color: '#4a4d4b' }}>
            Inspect saved plans or start a voice/text conversation.
          </p>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
          <button
            type="button"
            className="btn-primary"
            onClick={() => onNavigate('/activities')}
          >
            View activities
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => onNavigate('/assistant/conversation')}
          >
            Open conversation
          </button>
        </div>
      </div>

      {!loading && preview.length > 0 && (
        <div style={{ borderTop: '1px solid #e5e1d8', paddingTop: '0.75rem' }}>
          <ul
            style={{
              margin: 0,
              padding: 0,
              listStyle: 'none',
              display: 'grid',
              gap: '0.45rem',
            }}
          >
            {preview.map((a) => (
              <li
                key={a.id}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  gap: '0.75rem',
                  fontSize: '0.9rem',
                  color: '#1c1e1d',
                }}
              >
                <span>{a.title}</span>
                <span style={{ color: '#686c69' }}>
                  {a.scheduled_start
                    ? new Intl.DateTimeFormat(undefined, {
                        timeZone: householdTimezone,
                        dateStyle: 'short',
                        timeStyle: 'short',
                      }).format(new Date(a.scheduled_start))
                    : a.scheduled_date ?? 'Not scheduled'}
                </span>
              </li>
            ))}
          </ul>
          <button
            type="button"
            className="btn-link"
            style={{ marginTop: '0.5rem', padding: 0 }}
            onClick={() => onNavigate('/activities')}
          >
            View all activities
          </button>
        </div>
      )}
    </section>
  )
}
