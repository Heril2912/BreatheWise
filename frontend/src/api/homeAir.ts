/**
 * BreatheWise Home Air Action Plan & Filter Tracker API & Mock Adapter
 *
 * Implements typed API functions for household indoor air actions and filter replacements.
 * While VITE_USE_MOCKS=true (or backend unavailable), requests resolve via
 * an in-memory mock adapter representing realistic household actions and filter logs.
 *
 * All actions and filters are household-visible (no private redacting needed).
 * Concurrency uses version + 409 stale_version for edits and archives.
 */

import { apiClient, ApiError } from './client'
import { FIXTURE_CURRENT_USER, FIXTURE_MEMBERS } from './planner'
import { isHomeAirMocked } from '../shared/featureFlags'

export type HomeAirActionStatus = 'todo' | 'doing' | 'done'

export interface HomeAirAction {
  id: string
  householdId: string
  title: string
  status: HomeAirActionStatus
  room?: string | null
  ownerId?: string | null
  notes?: string | null
  isArchived: boolean
  version: number
  createdAt: string
  updatedAt: string
}

export interface CreateHomeAirActionInput {
  householdId: string
  title: string
  status?: HomeAirActionStatus
  room?: string | null
  ownerId?: string | null
  notes?: string | null
}

export interface UpdateHomeAirActionInput {
  title?: string
  status?: HomeAirActionStatus
  room?: string | null
  ownerId?: string | null
  notes?: string | null
}

export interface HomeAirFilter {
  id: string
  householdId: string
  location: string // e.g. "Living Room Purifier" or "Central HVAC"
  installedDate: string // YYYY-MM-DD local calendar date
  intervalDays: number // integer between 1 and 730
  notes?: string | null
  isArchived: boolean
  version: number
  createdAt: string
  updatedAt: string
}

export interface CreateHomeAirFilterInput {
  householdId: string
  location: string
  installedDate: string // YYYY-MM-DD
  intervalDays: number
  notes?: string | null
}

export interface UpdateHomeAirFilterInput {
  location?: string
  installedDate?: string
  intervalDays?: number
  notes?: string | null
}

export interface StarterIdea {
  id: string
  title: string
  room?: string
  notes?: string
}

/**
 * Verified starter ideas from US EPA indoor air quality guidance.
 * Disclaimed as general guidance, not medical advice.
 */
export const STARTER_IDEAS: StarterIdea[] = [
  {
    id: 'starter-exhaust',
    title: 'Run kitchen exhaust fan or open window while cooking',
    room: 'Kitchen',
    notes: 'Helps vent combustion particles and cooking fumes outdoors.',
  },
  {
    id: 'starter-smoke',
    title: 'Keep living areas smoke-free',
    room: 'Entire Home',
    notes: 'Avoid smoking or vaping indoors to prevent secondhand particle accumulation.',
  },
  {
    id: 'starter-air-out',
    title: 'Air out rooms when outdoor air is acceptable',
    room: 'Living Room',
    notes: 'Check local AirNow conditions before opening windows for cross-ventilation.',
  },
  {
    id: 'starter-filters',
    title: 'Replace HVAC and purifier filters on manufacturer schedule',
    room: 'HVAC / Purifiers',
    notes: 'Check the date printed on the filter or user manual for replacement frequency.',
  },
  {
    id: 'starter-gas-service',
    title: 'Schedule annual professional inspection for gas appliances',
    room: 'Utility / Kitchen',
    notes: 'Helps ensure proper combustion and venting of furnaces, water heaters, and stoves.',
  },
  {
    id: 'starter-candles',
    title: 'Reduce burning candles and incense indoors',
    room: 'Bedrooms',
    notes: 'Minimizes indoor soot and volatile organic compound generation.',
  },
]

// ---------------------------------------------------------------------------
// Date Math Helper: Local calendar date calculations (no UTC shifts)
// ---------------------------------------------------------------------------

/**
 * Parses YYYY-MM-DD into a local Date at midnight local time.
 */
export function parseLocalYmd(ymd: string): Date {
  const parts = ymd.split('-').map(Number)
  if (parts.length !== 3 || isNaN(parts[0]) || isNaN(parts[1]) || isNaN(parts[2])) {
    return new Date()
  }
  return new Date(parts[0], parts[1] - 1, parts[2], 0, 0, 0, 0)
}

/**
 * Formats a Date object into YYYY-MM-DD using local time.
 */
export function formatLocalYmd(d: Date): string {
  const year = d.getFullYear()
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

/**
 * Computes next replacement due date in local calendar time:
 * installedDate (YYYY-MM-DD) + intervalDays -> YYYY-MM-DD
 */
export function computeNextDueDate(installedDateYmd: string, intervalDays: number): string {
  const date = parseLocalYmd(installedDateYmd)
  date.setDate(date.getDate() + intervalDays)
  return formatLocalYmd(date)
}

export type FilterDueStatus = 'ok' | 'due_soon' | 'overdue'

export interface FilterDueCalculation {
  nextDueDate: string
  status: FilterDueStatus
  daysRemaining: number
}

/**
 * Computes due status based on today's local date.
 * - overdue: nextDueDate <= today
 * - due_soon: nextDueDate is within 14 days
 * - ok: more than 14 days remaining
 */
export function calculateFilterStatus(installedDateYmd: string, intervalDays: number, todayYmd?: string): FilterDueCalculation {
  const today = todayYmd ? parseLocalYmd(todayYmd) : new Date()
  today.setHours(0, 0, 0, 0)

  const dueDate = parseLocalYmd(installedDateYmd)
  dueDate.setDate(dueDate.getDate() + intervalDays)

  const diffTime = dueDate.getTime() - today.getTime()
  const daysRemaining = Math.round(diffTime / (1000 * 60 * 60 * 24))
  const nextDueDate = formatLocalYmd(dueDate)

  let status: FilterDueStatus = 'ok'
  if (daysRemaining < 0) {
    status = 'overdue'
  } else if (daysRemaining <= 14) {
    status = 'due_soon'
  }

  return { nextDueDate, status, daysRemaining }
}

// ---------------------------------------------------------------------------
// Mock In-Memory Store & Neutral Fixtures
// ---------------------------------------------------------------------------

const MOCK_ACTIONS: HomeAirAction[] = [
  {
    id: 'act-ha-01',
    householdId: 'hh-sharma-123',
    title: 'Run kitchen exhaust fan while cooking dinner',
    status: 'doing',
    room: 'Kitchen',
    ownerId: FIXTURE_CURRENT_USER.id,
    notes: 'Always switch to high during searing or high-heat frying.',
    isArchived: false,
    version: 1,
    createdAt: new Date(Date.now() - 86400000 * 3).toISOString(),
    updatedAt: new Date(Date.now() - 86400000 * 3).toISOString(),
  },
  {
    id: 'act-ha-02',
    householdId: 'hh-sharma-123',
    title: 'Air out bedrooms during morning breeze',
    status: 'todo',
    room: 'Bedrooms',
    ownerId: FIXTURE_MEMBERS[1]?.id ?? 'usr-2',
    notes: 'Check AirNow before opening windows. Open east-facing windows for 20 minutes.',
    isArchived: false,
    version: 1,
    createdAt: new Date(Date.now() - 86400000 * 2).toISOString(),
    updatedAt: new Date(Date.now() - 86400000 * 2).toISOString(),
  },
  {
    id: 'act-ha-03',
    householdId: 'hh-sharma-123',
    title: 'Wipe dust from living room air intake grille',
    status: 'done',
    room: 'Living Room',
    ownerId: FIXTURE_CURRENT_USER.id,
    notes: 'Used damp microfiber cloth so dust was not redistributed into the room.',
    isArchived: false,
    version: 2,
    createdAt: new Date(Date.now() - 86400000 * 5).toISOString(),
    updatedAt: new Date(Date.now() - 86400000 * 1).toISOString(),
  },
]

// Mock Filters with calculated neutral dates relative to today
const todayObj = new Date()
const sampleInstalledDate1 = formatLocalYmd(new Date(todayObj.getTime() - 86400000 * 80)) // installed 80 days ago, 90 day interval => due in 10 days (due_soon)
const sampleInstalledDate2 = formatLocalYmd(new Date(todayObj.getTime() - 86400000 * 200)) // installed 200 days ago, 180 day interval => overdue
const sampleInstalledDate3 = formatLocalYmd(new Date(todayObj.getTime() - 86400000 * 25)) // installed 25 days ago, 90 day interval => ok

const MOCK_FILTERS: HomeAirFilter[] = [
  {
    id: 'flt-ha-01',
    householdId: 'hh-sharma-123',
    location: 'Living Room Purifier',
    installedDate: sampleInstalledDate1,
    intervalDays: 90,
    notes: 'True HEPA replacement cartridge (Type B).',
    isArchived: false,
    version: 1,
    createdAt: new Date(Date.now() - 86400000 * 80).toISOString(),
    updatedAt: new Date(Date.now() - 86400000 * 80).toISOString(),
  },
  {
    id: 'flt-ha-02',
    householdId: 'hh-sharma-123',
    location: 'Central HVAC Return',
    installedDate: sampleInstalledDate2,
    intervalDays: 180,
    notes: '20x25x1 pleated filter located in main hallway return grille.',
    isArchived: false,
    version: 1,
    createdAt: new Date(Date.now() - 86400000 * 200).toISOString(),
    updatedAt: new Date(Date.now() - 86400000 * 200).toISOString(),
  },
  {
    id: 'flt-ha-03',
    householdId: 'hh-sharma-123',
    location: 'Master Bedroom Purifier',
    installedDate: sampleInstalledDate3,
    intervalDays: 90,
    notes: 'Compact bedroom unit pre-filter and carbon layer.',
    isArchived: false,
    version: 1,
    createdAt: new Date(Date.now() - 86400000 * 25).toISOString(),
    updatedAt: new Date(Date.now() - 86400000 * 25).toISOString(),
  },
]

// Dev/Mock In-memory store
let actionsStore: HomeAirAction[] = [...MOCK_ACTIONS]
let filtersStore: HomeAirFilter[] = [...MOCK_FILTERS]

export function resetHomeAirMockStore(): void {
  actionsStore = [...MOCK_ACTIONS]
  filtersStore = [...MOCK_FILTERS]
}

// ---------------------------------------------------------------------------
// API Methods
// ---------------------------------------------------------------------------

/**
 * List household Home Air actions (archived items excluded by default)
 */
export async function listHomeAirActions(householdId: string): Promise<HomeAirAction[]> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 120))
    return actionsStore
      .filter((a) => a.householdId === householdId && !a.isArchived)
      .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime())
  }

  const res = await apiClient<{ actions: HomeAirAction[] }>(
    `/api/v1/households/${encodeURIComponent(householdId)}/home-air/actions`
  )
  return res.actions.filter((a: HomeAirAction) => !a.isArchived)
}

/**
 * Get a single Home Air action by ID
 */
export async function getHomeAirAction(actionId: string): Promise<HomeAirAction> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 80))
    const found = actionsStore.find((a) => a.id === actionId)
    if (!found) {
      throw new ApiError('Home air action not found', { status: 404 })
    }
    return found
  }

  return apiClient<HomeAirAction>(`/api/v1/home-air/actions/${encodeURIComponent(actionId)}`)
}

/**
 * Create a new Home Air action
 */
export async function createHomeAirAction(input: CreateHomeAirActionInput): Promise<HomeAirAction> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 120))
    const now = new Date().toISOString()
    const newAction: HomeAirAction = {
      id: `act-ha-${Date.now()}`,
      householdId: input.householdId,
      title: input.title.trim(),
      status: input.status ?? 'todo',
      room: input.room?.trim() || null,
      ownerId: input.ownerId ?? null,
      notes: input.notes?.trim() || null,
      isArchived: false,
      version: 1,
      createdAt: now,
      updatedAt: now,
    }
    actionsStore = [newAction, ...actionsStore]
    return newAction
  }

  return apiClient<HomeAirAction>(
    `/api/v1/households/${encodeURIComponent(input.householdId)}/home-air/actions`,
    {
      method: 'POST',
      body: JSON.stringify(input),
    }
  )
}

/**
 * Update an existing Home Air action (uses optimistic concurrency If-Match: version)
 */
export async function updateHomeAirAction(
  actionId: string,
  version: number,
  input: UpdateHomeAirActionInput
): Promise<HomeAirAction> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 120))
    const index = actionsStore.findIndex((a) => a.id === actionId)
    if (index === -1) {
      throw new ApiError('Home air action not found', { status: 404 })
    }
    const current = actionsStore[index]

    // Stale version simulation
    if (current.version !== version) {
      throw new ApiError(
        'Someone else updated this action while you were editing it. Please reload to see the latest changes.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }

    const updated: HomeAirAction = {
      ...current,
      title: input.title !== undefined ? input.title.trim() : current.title,
      status: input.status !== undefined ? input.status : current.status,
      room: input.room !== undefined ? (input.room?.trim() || null) : current.room,
      ownerId: input.ownerId !== undefined ? input.ownerId : current.ownerId,
      notes: input.notes !== undefined ? (input.notes?.trim() || null) : current.notes,
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }
    actionsStore[index] = updated
    return updated
  }

  return apiClient<HomeAirAction>(
    `/api/v1/home-air/actions/${encodeURIComponent(actionId)}`,
    {
      method: 'PUT',
      headers: {
        'If-Match': String(version),
      },
      body: JSON.stringify(input),
    }
  )
}

/**
 * Archive an action
 */
export async function archiveHomeAirAction(actionId: string, version: number): Promise<HomeAirAction> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 100))
    const index = actionsStore.findIndex((a) => a.id === actionId)
    if (index === -1) {
      throw new ApiError('Home air action not found', { status: 404 })
    }
    const current = actionsStore[index]
    if (current.version !== version) {
      throw new ApiError(
        'Someone else updated this action while you were editing it.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }
    const archived: HomeAirAction = {
      ...current,
      isArchived: true,
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }
    actionsStore[index] = archived
    return archived
  }

  return apiClient<HomeAirAction>(
    `/api/v1/home-air/actions/${encodeURIComponent(actionId)}/archive`,
    {
      method: 'POST',
      body: JSON.stringify({ version }),
    }
  )
}

/**
 * List household Home Air filters (archived items excluded by default)
 */
export async function listHomeAirFilters(householdId: string): Promise<HomeAirFilter[]> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 120))
    return filtersStore
      .filter((f) => f.householdId === householdId && !f.isArchived)
      .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime())
  }

  const res = await apiClient<{ filters: HomeAirFilter[] }>(
    `/api/v1/households/${encodeURIComponent(householdId)}/home-air/filters`
  )
  return res.filters.filter((f: HomeAirFilter) => !f.isArchived)
}

/**
 * Get a single Home Air filter by ID
 */
export async function getHomeAirFilter(filterId: string): Promise<HomeAirFilter> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 80))
    const found = filtersStore.find((f) => f.id === filterId)
    if (!found) {
      throw new ApiError('Filter entry not found', { status: 404 })
    }
    return found
  }

  return apiClient<HomeAirFilter>(`/api/v1/home-air/filters/${encodeURIComponent(filterId)}`)
}

/**
 * Create a new filter tracker entry
 */
export async function createHomeAirFilter(input: CreateHomeAirFilterInput): Promise<HomeAirFilter> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 120))
    const now = new Date().toISOString()
    const newFilter: HomeAirFilter = {
      id: `flt-ha-${Date.now()}`,
      householdId: input.householdId,
      location: input.location.trim(),
      installedDate: input.installedDate,
      intervalDays: input.intervalDays,
      notes: input.notes?.trim() || null,
      isArchived: false,
      version: 1,
      createdAt: now,
      updatedAt: now,
    }
    filtersStore = [newFilter, ...filtersStore]
    return newFilter
  }

  return apiClient<HomeAirFilter>(
    `/api/v1/households/${encodeURIComponent(input.householdId)}/home-air/filters`,
    {
      method: 'POST',
      body: JSON.stringify(input),
    }
  )
}

/**
 * Update an existing filter tracker entry
 */
export async function updateHomeAirFilter(
  filterId: string,
  version: number,
  input: UpdateHomeAirFilterInput
): Promise<HomeAirFilter> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 120))
    const index = filtersStore.findIndex((f) => f.id === filterId)
    if (index === -1) {
      throw new ApiError('Filter entry not found', { status: 404 })
    }
    const current = filtersStore[index]

    if (current.version !== version) {
      throw new ApiError(
        'Someone else updated this filter while you were editing it. Please reload to see the latest changes.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }

    const updated: HomeAirFilter = {
      ...current,
      location: input.location !== undefined ? input.location.trim() : current.location,
      installedDate: input.installedDate !== undefined ? input.installedDate : current.installedDate,
      intervalDays: input.intervalDays !== undefined ? input.intervalDays : current.intervalDays,
      notes: input.notes !== undefined ? (input.notes?.trim() || null) : current.notes,
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }
    filtersStore[index] = updated
    return updated
  }

  return apiClient<HomeAirFilter>(
    `/api/v1/home-air/filters/${encodeURIComponent(filterId)}`,
    {
      method: 'PUT',
      headers: {
        'If-Match': String(version),
      },
      body: JSON.stringify(input),
    }
  )
}

/**
 * Archive a filter entry
 */
export async function archiveHomeAirFilter(filterId: string, version: number): Promise<HomeAirFilter> {
  const useMocks = isHomeAirMocked()

  if (useMocks) {
    await new Promise((resolve) => setTimeout(resolve, 100))
    const index = filtersStore.findIndex((f) => f.id === filterId)
    if (index === -1) {
      throw new ApiError('Filter entry not found', { status: 404 })
    }
    const current = filtersStore[index]
    if (current.version !== version) {
      throw new ApiError(
        'Someone else updated this filter while you were editing it.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }
    const archived: HomeAirFilter = {
      ...current,
      isArchived: true,
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }
    filtersStore[index] = archived
    return archived
  }

  return apiClient<HomeAirFilter>(
    `/api/v1/home-air/filters/${encodeURIComponent(filterId)}/archive`,
    {
      method: 'POST',
      body: JSON.stringify({ version }),
    }
  )
}
