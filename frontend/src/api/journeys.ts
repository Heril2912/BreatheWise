/**
 * BreatheWise Sustainable Journeys API & Mock Adapter
 *
 * Implements typed API functions for logging and coordinating household trips.
 * While VITE_USE_MOCKS=true (or backend unavailable), requests resolve via
 * an in-memory mock adapter representing a realistic household trip log.
 */

import { apiClient, ApiError } from './client'
import { FIXTURE_CURRENT_USER } from './planner'
import { isJourneysMocked } from '../shared/featureFlags'

export type JourneyMode = 'walk' | 'bike' | 'transit' | 'carpool' | 'car' | 'other'
export type JourneyVisibility = 'private' | 'selected' | 'household'
export type JourneyStatus = 'active' | 'cancelled'

export interface Journey {
  id: string
  householdId: string
  ownerId?: string | null
  isBusy: boolean
  title: string
  departureTime: string // ISO-8601 UTC
  origin: string
  destination: string
  mode: JourneyMode
  distanceKm?: number
  notes?: string
  visibility: JourneyVisibility
  selectedMemberIds?: string[]
  version: number
  status: JourneyStatus
  createdAt: string
  updatedAt: string
}

export interface CreateJourneyInput {
  householdId: string
  ownerId: string
  title: string
  departureTime: string
  origin: string
  destination: string
  mode: JourneyMode
  distanceKm?: number
  notes?: string
  visibility: JourneyVisibility
  selectedMemberIds?: string[]
}

export interface UpdateJourneyInput {
  title?: string
  departureTime?: string
  origin?: string
  destination?: string
  mode?: JourneyMode
  distanceKm?: number
  notes?: string
  visibility?: JourneyVisibility
  selectedMemberIds?: string[]
}

const getUseMocks = () => isJourneysMocked()

let mockSimulateFailure = false
export function setJourneysMockSimulateFailure(fail: boolean) {
  mockSimulateFailure = fail
}

// Helper to format ISO strings offset from current week
function getDateAtHour(daysFromToday: number, hour: number, minute = 0): string {
  const d = new Date()
  d.setDate(d.getDate() + daysFromToday)
  d.setHours(hour, minute, 0, 0)
  return d.toISOString()
}

// Neutral fixture dataset (errands, school runs, library trips; zero sensitive/medical visits)
const initialMockJourneys: Journey[] = [
  {
    id: 'jrn-01',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1', // Priya
    isBusy: false,
    title: 'Morning school commute drop-off',
    departureTime: getDateAtHour(0, 8, 10),
    origin: 'Home (Oakridge)',
    destination: 'Elmwood Elementary School',
    mode: 'bike',
    distanceKm: 2.4,
    notes: 'Took the neighborhood quiet streets and park connector path.',
    visibility: 'household',
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 19, 0),
    updatedAt: getDateAtHour(-1, 19, 0),
  },
  {
    id: 'jrn-02',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-2', // Rajesh
    isBusy: false,
    title: 'Midday grocery restocking trip',
    departureTime: getDateAtHour(0, 11, 30),
    origin: 'Home (Oakridge)',
    destination: 'Farmers Market Downtown',
    mode: 'transit',
    distanceKm: 5.2,
    notes: 'Took Route 14 express bus.',
    visibility: 'household',
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 20, 0),
    updatedAt: getDateAtHour(-1, 20, 0),
  },
  {
    id: 'jrn-03',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1', // Priya
    isBusy: false,
    title: 'Afternoon library study & book return',
    departureTime: getDateAtHour(0, 15, 0),
    origin: 'Elmwood Elementary',
    destination: 'Central Community Library',
    mode: 'walk',
    distanceKm: 1.1,
    notes: 'Walked along tree-lined sidewalk.',
    visibility: 'household',
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 21, 0),
    updatedAt: getDateAtHour(-1, 21, 0),
  },
  {
    id: 'jrn-04',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-2', // Rajesh
    isBusy: false,
    title: 'Hardware store materials pickup',
    departureTime: getDateAtHour(0, 17, 15),
    origin: 'Home',
    destination: 'Highland Building Supply',
    mode: 'car',
    distanceKm: 8.5,
    notes: 'Transporting replacement air filters and bulky tools.',
    visibility: 'household',
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 21, 30),
    updatedAt: getDateAtHour(-1, 21, 30),
  },
  {
    id: 'jrn-05',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-2', // Rajesh (Private trip - other viewers see "Busy" with no origin/destination/mode)
    isBusy: false,
    title: 'Confidential personal appointment',
    departureTime: getDateAtHour(1, 14, 0),
    origin: 'Home',
    destination: 'Financial Plaza',
    mode: 'transit',
    distanceKm: 6.0,
    notes: 'Private legal consultation.',
    visibility: 'private',
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(0, 9, 0),
    updatedAt: getDateAtHour(0, 9, 0),
  },
  {
    id: 'jrn-06',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-3', // Aarav
    isBusy: false,
    title: 'Weekend youth soccer practice carpool',
    departureTime: getDateAtHour(2, 9, 0),
    origin: 'Oakridge Community Corner',
    destination: 'North Ridge Sports Complex',
    mode: 'carpool',
    distanceKm: 7.0,
    notes: 'Carpooling with neighboring families.',
    visibility: 'household',
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(0, 10, 0),
    updatedAt: getDateAtHour(0, 10, 0),
  },
  {
    id: 'jrn-07',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1',
    isBusy: false,
    title: 'Evening neighborhood dog walk',
    departureTime: getDateAtHour(-1, 18, 30),
    origin: 'Home',
    destination: 'Park Perimeter Loop',
    mode: 'walk',
    distanceKm: 1.8,
    notes: 'Leisurely evening loop.',
    visibility: 'household',
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-2, 10, 0),
    updatedAt: getDateAtHour(-2, 10, 0),
  },
]

let mockJourneys: Journey[] = [...initialMockJourneys]

export function resetMockJourneys() {
  mockJourneys = [...initialMockJourneys]
}

/**
 * Privacy Rule for Sustainable Journeys:
 * Full details are accessible ONLY if:
 * 1. The viewer is the owner, OR
 * 2. Visibility is 'household', OR
 * 3. Visibility is 'selected' and viewer ID is in selectedMemberIds.
 *
 * Otherwise: ownerId null, no title/origin/destination/notes/distance/mode;
 * returns an anonymous "Busy" block with isBusy: true.
 */
export function sanitizeJourneyForViewer(journey: Journey, viewerId: string): Journey {
  const isOwner = journey.ownerId === viewerId
  const isHousehold = journey.visibility === 'household'
  const isSelected = journey.visibility === 'selected' && (journey.selectedMemberIds || []).includes(viewerId)

  if (isOwner || isHousehold || isSelected) {
    return { ...journey, isBusy: false }
  }

  // Sanitized anonymous Busy block (time only, places/notes/mode hidden)
  return {
    ...journey,
    isBusy: true,
    ownerId: null,
    title: 'Busy',
    origin: '',
    destination: '',
    mode: 'other',
    distanceKm: undefined,
    notes: undefined,
    visibility: 'private',
    selectedMemberIds: undefined,
  }
}

/**
 * Checks if a given UTC ISO string falls within the 7-day week starting on weekStart (YYYY-MM-DD)
 * in the specified time zone.
 */
function isWithinWeek(isoUtcString: string, weekStartStr: string, timezone: string): boolean {
  try {
    const d = new Date(isoUtcString)
    const formatter = new Intl.DateTimeFormat('en-CA', {
      timeZone: timezone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    })
    const dateStr = formatter.format(d) // YYYY-MM-DD

    const itemDate = new Date(`${dateStr}T00:00:00`)
    const startDate = new Date(`${weekStartStr}T00:00:00`)
    const diffDays = (itemDate.getTime() - startDate.getTime()) / (1000 * 60 * 60 * 24)
    return diffDays >= 0 && diffDays < 7
  } catch {
    return true
  }
}

/**
 * Lists household journeys for a specific 7-day week starting on weekStart.
 */
export async function listJourneys(
  householdId: string,
  weekStart: string,
  timezone = 'UTC'
): Promise<{ journeys: Journey[] }> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const filtered = mockJourneys.filter((j) => {
      if (j.householdId !== householdId) return false
      return isWithinWeek(j.departureTime, weekStart, timezone)
    })

    const sanitized = filtered.map((j) => sanitizeJourneyForViewer(j, FIXTURE_CURRENT_USER.id))
    return { journeys: sanitized }
  }

  const queryParams = new URLSearchParams({ weekStart, timezone })
  return apiClient<{ journeys: Journey[] }>(
    `/api/v1/households/${householdId}/journeys?${queryParams.toString()}`
  )
}

/**
 * Fetches a single journey by ID.
 */
export async function getJourney(id: string): Promise<Journey> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const found = mockJourneys.find((j) => j.id === id)
    if (!found) {
      throw new ApiError('Journey not found', { status: 404 })
    }

    return sanitizeJourneyForViewer(found, FIXTURE_CURRENT_USER.id)
  }

  return apiClient<Journey>(`/api/v1/journeys/${id}`)
}

/**
 * Logs a new journey.
 */
export async function createJourney(input: CreateJourneyInput): Promise<Journey> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const nowIso = new Date().toISOString()
    const newJourney: Journey = {
      id: `jrn-${Date.now()}`,
      householdId: input.householdId,
      ownerId: input.ownerId,
      isBusy: false,
      title: input.title.trim(),
      departureTime: input.departureTime,
      origin: input.origin.trim(),
      destination: input.destination.trim(),
      mode: input.mode,
      distanceKm: input.distanceKm,
      notes: input.notes?.trim() || undefined,
      visibility: input.visibility,
      selectedMemberIds: input.selectedMemberIds,
      version: 1,
      status: 'active',
      createdAt: nowIso,
      updatedAt: nowIso,
    }

    mockJourneys.push(newJourney)
    return newJourney
  }

  return apiClient<Journey>(`/api/v1/households/${input.householdId}/journeys`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

/**
 * Updates an existing journey with optimistic concurrency check.
 */
export async function updateJourney(
  id: string,
  input: UpdateJourneyInput,
  version: number
): Promise<Journey> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    // Dev-only conflict test trigger
    if (import.meta.env.DEV && input.title?.toLowerCase().startsWith('conflict-test')) {
      throw new ApiError(
        'Someone else updated this journey while you were editing it. Please reload to see the latest changes.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }

    const idx = mockJourneys.findIndex((j) => j.id === id)
    if (idx === -1) {
      throw new ApiError('Journey not found', { status: 404 })
    }

    const current = mockJourneys[idx]
    if (current.version !== version) {
      throw new ApiError(
        'Someone else updated this journey while you were editing it. Please reload to see the latest changes.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }

    const updated: Journey = {
      ...current,
      ...(input.title !== undefined ? { title: input.title.trim() } : {}),
      ...(input.departureTime !== undefined ? { departureTime: input.departureTime } : {}),
      ...(input.origin !== undefined ? { origin: input.origin.trim() } : {}),
      ...(input.destination !== undefined ? { destination: input.destination.trim() } : {}),
      ...(input.mode !== undefined ? { mode: input.mode } : {}),
      ...(input.distanceKm !== undefined ? { distanceKm: input.distanceKm } : {}),
      ...(input.notes !== undefined ? { notes: input.notes.trim() || undefined } : {}),
      ...(input.visibility !== undefined ? { visibility: input.visibility } : {}),
      ...(input.selectedMemberIds !== undefined ? { selectedMemberIds: input.selectedMemberIds } : {}),
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }

    mockJourneys[idx] = updated
    return updated
  }

  return apiClient<Journey>(`/api/v1/journeys/${id}`, {
    method: 'PUT',
    headers: { 'If-Match': String(version) },
    body: JSON.stringify(input),
  })
}

/**
 * Cancels a journey with optimistic version check.
 */
export async function cancelJourney(id: string, version: number): Promise<Journey> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const idx = mockJourneys.findIndex((j) => j.id === id)
    if (idx === -1) {
      throw new ApiError('Journey not found', { status: 404 })
    }

    const current = mockJourneys[idx]
    if (current.version !== version) {
      throw new ApiError('Journey was modified concurrently', { status: 409 })
    }

    const updated: Journey = {
      ...current,
      status: 'cancelled',
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }

    mockJourneys[idx] = updated
    return updated
  }

  return apiClient<Journey>(`/api/v1/journeys/${id}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ version }),
  })
}
