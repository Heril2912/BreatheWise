import { useState, useEffect, useCallback } from 'react'
import { fetchActivitiesList, type SavedActivity } from '../../api/assistant'
import { ApiError } from '../../api/client'
import { formatTimeInTimeZone, getTodayYmdInTimeZone } from '../../shared/dateTime'
import { Button } from '../../components/Button'

interface TodayScheduleCardProps {
  householdId: string
  timezone: string
  isFixture?: boolean
  onNavigate: (route: string) => void
}

export function TodayScheduleCard({
  householdId,
  timezone,
  isFixture = false,
  onNavigate,
}: TodayScheduleCardProps) {
  const [items, setItems] = useState<SavedActivity[]>([])
  const [loading, setLoading] = useState(!isFixture)
  const [error, setError] = useState<string | null>(null)

  const todayYmd = getTodayYmdInTimeZone(timezone)

  const loadToday = useCallback(
    async (signal?: AbortSignal) => {
      if (isFixture) {
        setLoading(false)
        return
      }
      setLoading(true)
      setError(null)
      try {
        const res = await fetchActivitiesList(
          householdId,
          {
            from_date: todayYmd,
            to_date: todayYmd,
            limit: 6,
            offset: 0,
          },
          signal
        )
        if (!signal?.aborted) {
          setItems(res.activities)
        }
      } catch (err) {
        if (signal?.aborted || (err instanceof ApiError && err.isAborted)) return
        setError(err instanceof Error ? err.message : 'Unable to load today’s schedule.')
      } finally {
        if (!signal?.aborted) {
          setLoading(false)
        }
      }
    },
    [householdId, todayYmd, isFixture]
  )

  useEffect(() => {
    setItems([])
    const ctrl = new AbortController()
    void loadToday(ctrl.signal)
    return () => ctrl.abort()
  }, [loadToday])

  return (
    <section className="dashboard-card" aria-labelledby="today-plans-heading">
      <div className="card-header-row">
        <div>
          <h2 id="today-plans-heading" className="card-heading">
            Today&apos;s plans
          </h2>
          <p className="section-description">
            Scheduled items for {todayYmd} ({timezone}).
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <Button variant="secondary" size="sm" onClick={() => onNavigate('/assistant')}>
            Ask Assistant
          </Button>
          <Button variant="primary" size="sm" onClick={() => onNavigate('/planner')}>
            Open Planner
          </Button>
        </div>
      </div>

      {isFixture ? (
        <p className="section-description" style={{ marginTop: '12px' }}>
          Fixture overview active. Open Planner or Assistant with <code>?fixture=1</code> to inspect sample activities.
        </p>
      ) : loading ? (
        <p className="section-description" style={{ marginTop: '12px' }}>
          Loading today&apos;s household plans…
        </p>
      ) : error ? (
        <div className="status-banner status-banner-error" role="alert" style={{ marginTop: '12px' }}>
          <span>{error}</span>
          <button
            type="button"
            className="inline-action-btn"
            onClick={() => void loadToday()}
          >
            Retry
          </button>
        </div>
      ) : items.length === 0 ? (
        <p className="section-description" style={{ marginTop: '12px' }}>
          No activities scheduled for today yet. Use Planner or Assistant to add one.
        </p>
      ) : (
        <ul
          style={{
            listStyle: 'none',
            padding: 0,
            margin: '14px 0 0',
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
          }}
        >
          {items.map((act) => (
            <li
              key={act.id}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '12px',
                padding: '10px 12px',
                borderRadius: '10px',
                backgroundColor: '#1C1D20',
                border: '1px solid #32353B',
                flexWrap: 'wrap',
              }}
            >
              <span style={{ fontWeight: 500, color: '#F2F4F1', fontSize: '0.9375rem' }}>
                {act.title}
              </span>
              <span
                style={{
                  fontFamily: 'var(--bw-font-mono)',
                  fontSize: '0.8125rem',
                  color: '#FFC928',
                }}
              >
                {act.scheduled_start
                  ? formatTimeInTimeZone(act.scheduled_start, timezone)
                  : act.scheduled_date
                    ? 'All day'
                    : 'Unscheduled'}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
