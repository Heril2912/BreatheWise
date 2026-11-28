/**
 * Timezone-aware calendar date and time helpers for BreatheWise.
 * Uses the household's IANA timezone consistently instead of browser-local time.
 */

export function isValidYmd(ymd: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(ymd)) return false
  const [y, m, d] = ymd.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  return (
    dt.getUTCFullYear() === y &&
    dt.getUTCMonth() === m - 1 &&
    dt.getUTCDate() === d
  )
}

export function formatYmdInTimeZone(dateInput: Date | string, timeZone = 'UTC'): string {
  const d = typeof dateInput === 'string' ? new Date(dateInput) : dateInput
  if (isNaN(d.getTime())) return ''
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).formatToParts(d)
    const y = parts.find((p) => p.type === 'year')?.value
    const m = parts.find((p) => p.type === 'month')?.value
    const day = parts.find((p) => p.type === 'day')?.value
    if (y && m && day) return `${y}-${m}-${day}`
  } catch {
    // Fallback below
  }
  const year = d.getUTCFullYear()
  const month = String(d.getUTCMonth() + 1).padStart(2, '0')
  const day = String(d.getUTCDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

export function getTodayYmdInTimeZone(timeZone = 'UTC'): string {
  return formatYmdInTimeZone(new Date(), timeZone)
}

export function shiftYmd(ymd: string, deltaDays: number): string {
  if (!isValidYmd(ymd)) return ymd
  const [y, m, d] = ymd.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays))
  const ny = dt.getUTCFullYear()
  const nm = String(dt.getUTCMonth() + 1).padStart(2, '0')
  const nd = String(dt.getUTCDate()).padStart(2, '0')
  return `${ny}-${nm}-${nd}`
}

export function getMondayOfWeekYmd(ymd: string): string {
  if (!isValidYmd(ymd)) return ymd
  const [y, m, d] = ymd.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d))
  const dayOfWeek = dt.getUTCDay() // 0 = Sun, 1 = Mon, ...
  const diff = dayOfWeek === 0 ? -6 : 1 - dayOfWeek
  return shiftYmd(ymd, diff)
}

export function formatTimeInTimeZone(iso: string, timeZone = 'UTC'): string {
  try {
    const d = new Date(iso)
    if (isNaN(d.getTime())) return iso
    return new Intl.DateTimeFormat('en-US', {
      timeZone,
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    }).format(d)
  } catch {
    return iso
  }
}

export function formatHourLabel(hour24: number): string {
  const h = ((hour24 % 24) + 24) % 24
  if (h === 0) return '12:00 AM'
  if (h < 12) return `${h}:00 AM`
  if (h === 12) return '12:00 PM'
  return `${h - 12}:00 PM`
}

export function getHourInTimeZone(iso: string, timeZone = 'UTC'): number {
  try {
    const d = new Date(iso)
    if (isNaN(d.getTime())) return 0
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone,
      hour: '2-digit',
      hour12: false,
    }).formatToParts(d)
    const hr = Number(parts.find((p) => p.type === 'hour')?.value ?? '0')
    return hr === 24 ? 0 : hr
  } catch {
    return new Date(iso).getHours()
  }
}

export function getHhMmInTimeZone(iso: string, timeZone = 'UTC'): string {
  try {
    const d = new Date(iso)
    if (isNaN(d.getTime())) return '09:00'
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone,
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(d)
    let hr = parts.find((p) => p.type === 'hour')?.value ?? '09'
    const min = parts.find((p) => p.type === 'minute')?.value ?? '00'
    if (hr === '24') hr = '00'
    return `${hr.padStart(2, '0')}:${min.padStart(2, '0')}`
  } catch {
    return '09:00'
  }
}

export function formatYmdDisplay(ymd: string, includeYear = false): string {
  if (!isValidYmd(ymd)) return ymd
  const [y, m, d] = ymd.split('-').map(Number)
  const dt = new Date(Date.UTC(y, m - 1, d, 12, 0, 0))
  return new Intl.DateTimeFormat('en-US', {
    timeZone: 'UTC',
    weekday: includeYear ? undefined : 'short',
    month: 'short',
    day: 'numeric',
    ...(includeYear ? { year: 'numeric' } : {}),
  }).format(dt)
}

/**
 * Converts a wall-clock YYYY-MM-DD and HH:MM in the specified IANA timezone to a UTC ISO-8601 string.
 */
export function zonedDateTimeToUtcIso(ymd: string, hhmm: string, timeZone = 'UTC'): string {
  const [y, m, d] = ymd.split('-').map(Number)
  const [hh, mm] = hhmm.split(':').map(Number)
  const utcGuessMs = Date.UTC(y, m - 1, d, hh, mm, 0, 0)

  try {
    const guessDate = new Date(utcGuessMs)
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    }).formatToParts(guessDate)

    const getNum = (type: string) => Number(parts.find((p) => p.type === type)?.value ?? '0')
    let tzHour = getNum('hour')
    if (tzHour === 24) tzHour = 0
    const tzWallAsUtcMs = Date.UTC(
      getNum('year'),
      getNum('month') - 1,
      getNum('day'),
      tzHour,
      getNum('minute'),
      getNum('second'),
      0
    )
    const offsetMs = tzWallAsUtcMs - utcGuessMs
    return new Date(utcGuessMs - offsetMs).toISOString()
  } catch {
    return new Date(utcGuessMs).toISOString()
  }
}
