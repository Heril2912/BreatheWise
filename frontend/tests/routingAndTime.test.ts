import assert from 'node:assert/strict'
import test from 'node:test'
import { sanitizeReturnTo } from '../src/shared/routing.ts'
import {
  PRIMARY_DESTINATIONS,
  RETIRED_DESTINATION_ALIASES,
  isProtectedWorkspacePath,
  resolveWorkspaceNavTitle,
} from '../src/shared/navigation.ts'
import {
  formatYmdInTimeZone,
  getHhMmInTimeZone,
  isValidYmd,
  shiftYmd,
  zonedDateTimeToUtcIso,
} from '../src/shared/dateTime.ts'

test('sanitizeReturnTo preserves internal routes and rejects unsafe redirects', () => {
  assert.equal(sanitizeReturnTo('/planner?date=2026-11-29'), '/planner?date=2026-11-29')
  assert.equal(sanitizeReturnTo('/assistant'), '/assistant')
  assert.equal(sanitizeReturnTo('//evil.com'), '/dashboard')
  assert.equal(sanitizeReturnTo('https://evil.com'), '/dashboard')
  assert.equal(sanitizeReturnTo('javascript:alert(1)'), '/dashboard')
  assert.equal(sanitizeReturnTo(''), '/dashboard')
})

test('household timezone helpers convert IST wall-clock times accurately', () => {
  assert.equal(isValidYmd('2026-11-29'), true)
  assert.equal(isValidYmd('2026-02-30'), false)
  assert.equal(shiftYmd('2026-11-28', 2), '2026-11-30')

  const utcIso = zonedDateTimeToUtcIso('2026-11-29', '07:30', 'Asia/Kolkata')
  assert.equal(utcIso, '2026-11-29T02:00:00.000Z')
  assert.equal(formatYmdInTimeZone(utcIso, 'Asia/Kolkata'), '2026-11-29')
  assert.equal(getHhMmInTimeZone(utcIso, 'Asia/Kolkata'), '07:30')
})

test('shared navigation excludes removed pages and preserves compatibility aliases', () => {
  const routes = PRIMARY_DESTINATIONS.map((d) => d.route)
  assert.deepEqual(routes, ['/', '/assistant', '/planner', '/household'])
  assert.equal(routes.includes('/journeys'), false)
  assert.equal(routes.includes('/home-air'), false)

  assert.equal(RETIRED_DESTINATION_ALIASES['/journeys'], '/dashboard')
  assert.equal(RETIRED_DESTINATION_ALIASES['/home-air'], '/dashboard')
  assert.equal(RETIRED_DESTINATION_ALIASES['/assistant/tools'], '/assistant')
  assert.equal(RETIRED_DESTINATION_ALIASES['/activities'], '/planner')

  assert.equal(isProtectedWorkspacePath('/journeys'), true)
  assert.equal(isProtectedWorkspacePath('/home-air'), true)
  assert.equal(isProtectedWorkspacePath('/login'), false)

  assert.equal(resolveWorkspaceNavTitle('assistant'), 'Assistant')
  assert.equal(resolveWorkspaceNavTitle('planner'), 'Planner')
  assert.equal(resolveWorkspaceNavTitle('overview'), 'Overview')
})
