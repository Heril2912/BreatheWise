/**
 * BreatheWise Family Day Planner API & Mock Adapter
 *
 * Implements typed API functions for family activities.
 * While VITE_USE_MOCKS=true (or backend unavailable), requests resolve via
 * an in-memory mock adapter representing a realistic household day plan.
 */

import { apiClient, ApiError } from './client'
import { isPlannerMocked } from '../shared/featureFlags'

export type ActivityPriority = 'low' | 'normal' | 'high' | 'essential'
export type ActivityFlexibility = 'locked' | 'movable'
export type ActivityVisibility = 'private' | 'selected' | 'household'
export type ActivityStatus = 'active' | 'completed' | 'cancelled'

export type ActivityTiming =
  | { kind: 'fixed'; start: string } // ISO-8601 UTC
  | { kind: 'window'; earliestStart: string; latestEnd: string } // ISO-8601 UTC

export interface Activity {
  id: string
  householdId: string
  ownerId?: string | null
  isBusy: boolean
  title: string
  description: string
  desiredResponsibleMemberId: string | null
  acceptedAssigneeId: string | null
  timing: ActivityTiming
  durationMinutes: number
  priority: ActivityPriority
  flexibility: ActivityFlexibility
  location?: string
  visibility: ActivityVisibility
  selectedMemberIds?: string[]
  allowMatching: boolean
  version: number
  status: ActivityStatus
  createdAt: string
  updatedAt: string
}

export interface CreateActivityInput {
  householdId: string
  ownerId: string
  title: string
  description?: string
  desiredResponsibleMemberId?: string | null
  acceptedAssigneeId?: string | null
  timing: ActivityTiming
  durationMinutes: number
  priority: ActivityPriority
  flexibility: ActivityFlexibility
  location?: string
  visibility: ActivityVisibility
  selectedMemberIds?: string[]
  allowMatching: boolean
}

export interface UpdateActivityInput {
  title?: string
  description?: string
  desiredResponsibleMemberId?: string | null
  acceptedAssigneeId?: string | null
  timing?: ActivityTiming
  durationMinutes?: number
  priority?: ActivityPriority
  flexibility?: ActivityFlexibility
  location?: string
  visibility?: ActivityVisibility
  selectedMemberIds?: string[]
  allowMatching?: boolean
}

// Replaced by centralized isPlannerMocked()
const getUseMocks = () => isPlannerMocked()

// Dev-only failure simulation toggle
let mockSimulateFailure = false
export function setMockSimulateFailure(fail: boolean) {
  mockSimulateFailure = fail
}

/**
 * Standard fictional household members:
 * - usr-1: Priya Sharma (Current User, Admin)
 * - usr-2: Rajesh Sharma (Member, Adult)
 * - usr-3: Aarav Sharma (Member, Teen)
 * - usr-4: Ananya Sharma (Member, Child)
 */
export const FIXTURE_MEMBERS = [
  { id: 'usr-1', displayName: 'Priya Sharma', role: 'administrator' as const },
  { id: 'usr-2', displayName: 'Rajesh Sharma', role: 'member' as const },
  { id: 'usr-3', displayName: 'Aarav Sharma', role: 'member' as const },
  { id: 'usr-4', displayName: 'Ananya Sharma', role: 'member' as const },
]

export const FIXTURE_CURRENT_USER = FIXTURE_MEMBERS[0] // Priya Sharma

// Helper to format ISO strings for today & tomorrow
function getDateAtHour(daysFromToday: number, hour: number, minute = 0): string {
  const d = new Date()
  d.setDate(d.getDate() + daysFromToday)
  d.setHours(hour, minute, 0, 0)
  return d.toISOString()
}

// Initial mock dataset (neutral household errands, zero health/medical data)
const initialMockActivities: Activity[] = [
  {
    id: 'act-01',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1', // Priya
    title: 'Morning neighborhood dog walk',
    description: 'Walk Bella around the local park loop before school traffic starts.',
    desiredResponsibleMemberId: 'usr-1',
    acceptedAssigneeId: 'usr-1',
    timing: {
      kind: 'fixed',
      start: getDateAtHour(0, 7, 0),
    },
    durationMinutes: 45,
    priority: 'normal',
    flexibility: 'locked',
    location: 'Maple Ridge Park Loop',
    visibility: 'household',
    allowMatching: true,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 20, 0),
    updatedAt: getDateAtHour(-1, 20, 0),
  },
  {
    id: 'act-02',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-2', // Rajesh
    title: 'Grocery run & pantry restocking',
    description: 'Pick up fresh produce, oats, and household paper towels.',
    desiredResponsibleMemberId: 'usr-2',
    acceptedAssigneeId: 'usr-2',
    timing: {
      kind: 'window',
      earliestStart: getDateAtHour(0, 9, 30),
      latestEnd: getDateAtHour(0, 12, 0),
    },
    durationMinutes: 60,
    priority: 'normal',
    flexibility: 'movable',
    location: 'Downtown Farmers Market',
    visibility: 'household',
    allowMatching: true,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 21, 0),
    updatedAt: getDateAtHour(-1, 21, 0),
  },
  {
    id: 'act-03',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-2', // Rajesh (Private activity - other viewers only see "Busy")
    title: 'Personal quarterly financial review',
    description: 'Confidential tax and investment planning consultation.',
    desiredResponsibleMemberId: 'usr-2',
    acceptedAssigneeId: 'usr-2',
    timing: {
      kind: 'fixed',
      start: getDateAtHour(0, 13, 0),
    },
    durationMinutes: 60,
    priority: 'normal',
    flexibility: 'locked',
    location: 'Home Study',
    visibility: 'private',
    allowMatching: false,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 21, 30),
    updatedAt: getDateAtHour(-1, 21, 30),
  },
  {
    id: 'act-04',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1', // Priya
    title: 'Return library books',
    description: 'Drop off returned science and history books at the central branch drop box.',
    desiredResponsibleMemberId: 'usr-3', // Desired: Aarav
    acceptedAssigneeId: null, // Not accepted yet!
    timing: {
      kind: 'window',
      earliestStart: getDateAtHour(0, 14, 0),
      latestEnd: getDateAtHour(0, 17, 0),
    },
    durationMinutes: 30,
    priority: 'low',
    flexibility: 'movable',
    location: 'Central Community Library',
    visibility: 'household',
    allowMatching: true,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 22, 0),
    updatedAt: getDateAtHour(-1, 22, 0),
  },
  {
    id: 'act-05',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1', // Priya
    title: 'School pickup (Elementary)',
    description: 'Pick up Ananya from east gate. Must be on time, cannot be delayed.',
    desiredResponsibleMemberId: null,
    acceptedAssigneeId: null, // Essential with NO assignee -> Needs someone warning!
    timing: {
      kind: 'fixed',
      start: getDateAtHour(0, 15, 15),
    },
    durationMinutes: 30,
    priority: 'essential',
    flexibility: 'locked',
    location: 'East Gate, Elmwood Elementary',
    visibility: 'household',
    allowMatching: true,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 22, 15),
    updatedAt: getDateAtHour(-1, 22, 15),
  },
  {
    id: 'act-06',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1',
    title: 'Bicycle tire check & chain lubrication',
    description: 'Tune up commuter bikes and check child helmet straps.',
    desiredResponsibleMemberId: 'usr-2',
    acceptedAssigneeId: 'usr-2',
    timing: {
      kind: 'window',
      earliestStart: getDateAtHour(0, 17, 30),
      latestEnd: getDateAtHour(0, 19, 30),
    },
    durationMinutes: 45,
    priority: 'normal',
    flexibility: 'movable',
    location: 'Garage / Driveway',
    visibility: 'household',
    allowMatching: false,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(-1, 22, 30),
    updatedAt: getDateAtHour(-1, 22, 30),
  },
  // Tomorrow's Activities
  {
    id: 'act-07',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-1',
    title: 'Weekly recycling & compost sorting',
    description: 'Sort cardboard, clean containers, and roll curbside bins to street.',
    desiredResponsibleMemberId: 'usr-3',
    acceptedAssigneeId: 'usr-3',
    timing: {
      kind: 'fixed',
      start: getDateAtHour(1, 8, 0),
    },
    durationMinutes: 30,
    priority: 'normal',
    flexibility: 'locked',
    location: 'Curbside',
    visibility: 'household',
    allowMatching: true,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(0, 10, 0),
    updatedAt: getDateAtHour(0, 10, 0),
  },
  {
    id: 'act-08',
    householdId: 'hh-sharma-123',
    ownerId: 'usr-2',
    title: 'Hardware store pickup (Air Filters)',
    description: 'Pick up replacement MERV-13 filters ordered online.',
    desiredResponsibleMemberId: null,
    acceptedAssigneeId: null,
    timing: {
      kind: 'window',
      earliestStart: getDateAtHour(1, 10, 0),
      latestEnd: getDateAtHour(1, 13, 0),
    },
    durationMinutes: 45,
    priority: 'high',
    flexibility: 'movable',
    location: 'Highland Hardware',
    visibility: 'household',
    allowMatching: true,
    isBusy: false,
    version: 1,
    status: 'active',
    createdAt: getDateAtHour(0, 11, 0),
    updatedAt: getDateAtHour(0, 11, 0),
  },
]

// In-memory activity store
let mockActivities: Activity[] = [...initialMockActivities]

export function resetMockActivities() {
  mockActivities = [...initialMockActivities]
}

/**
 * Filter activities for a specific local calendar date in the specified IANA time zone.
 */
function isSameDateInTimezone(isoUtcString: string, targetDateStr: string, timezone: string): boolean {
  try {
    const d = new Date(isoUtcString)
    const formatter = new Intl.DateTimeFormat('en-CA', {
      timeZone: timezone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    })
    const formatted = formatter.format(d) // YYYY-MM-DD
    return formatted === targetDateStr
  } catch {
    return isoUtcString.startsWith(targetDateStr)
  }
}

/**
 * Privacy Rule:
 * Full details are accessible ONLY if:
 * 1. The viewer is the owner, OR
 * 2. Visibility is 'household', OR
 * 3. Visibility is 'selected' and viewer ID is in selectedMemberIds.
 *
 * Otherwise, the activity must be sanitized into an anonymous "Busy" block.
 */
export function sanitizeActivityForViewer(activity: Activity, viewerId: string): Activity {
  const isOwner = activity.ownerId === viewerId
  const isHousehold = activity.visibility === 'household'
  const isSelected = activity.visibility === 'selected' && (activity.selectedMemberIds || []).includes(viewerId)

  if (isOwner || isHousehold || isSelected) {
    return { ...activity, isBusy: false }
  }

  // Sanitized anonymous Busy block (time only, no title, location, description, or purpose)
  return {
    ...activity,
    isBusy: true,
    ownerId: null,
    title: 'Busy',
    description: '',
    location: undefined,
    desiredResponsibleMemberId: null,
    acceptedAssigneeId: null,
    selectedMemberIds: undefined,
    priority: 'normal',
    flexibility: 'locked',
    visibility: 'private',
    allowMatching: false,
  }
}

/**
 * Lists household activities for a specific local date and timezone.
 * Note: Privacy filtering is performed server-side based on the authenticated session.
 * In mock mode, the fixture's current user identity (FIXTURE_CURRENT_USER.id) is used internally.
 */
export async function listActivities(
  householdId: string,
  date: string,
  timezone = 'UTC'
): Promise<{ activities: Activity[] }> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const filtered = mockActivities.filter((act) => {
      if (act.householdId !== householdId) return false
      const startIso = act.timing.kind === 'fixed' ? act.timing.start : act.timing.earliestStart
      return isSameDateInTimezone(startIso, date, timezone)
    })

    const sanitized = filtered.map((act) => sanitizeActivityForViewer(act, FIXTURE_CURRENT_USER.id))
    return { activities: sanitized }
  }

  const queryParams = new URLSearchParams({ date, timezone })
  return apiClient<{ activities: Activity[] }>(
    `/api/v1/households/${householdId}/planner/activities?${queryParams.toString()}`
  )
}

/**
 * Fetches a single activity by ID.
 * Privacy filtering is performed server-side based on the authenticated session.
 */
export async function getActivity(id: string): Promise<Activity> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const found = mockActivities.find((a) => a.id === id)
    if (!found) {
      throw new ApiError('Activity not found', { status: 404 })
    }

    return sanitizeActivityForViewer(found, FIXTURE_CURRENT_USER.id)
  }

  return apiClient<Activity>(`/api/v1/planner/activities/${id}`)
}

/**
 * Creates a new activity.
 */
export async function createActivity(input: CreateActivityInput): Promise<Activity> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const nowIso = new Date().toISOString()
    const newActivity: Activity = {
      id: `act-${Date.now()}`,
      householdId: input.householdId,
      ownerId: input.ownerId,
      title: input.title.trim(),
      description: (input.description || '').trim(),
      desiredResponsibleMemberId: input.desiredResponsibleMemberId || null,
      acceptedAssigneeId: input.acceptedAssigneeId || null,
      timing: input.timing,
      durationMinutes: input.durationMinutes,
      priority: input.priority,
      flexibility: input.flexibility,
      location: input.location?.trim() || undefined,
      visibility: input.visibility,
      selectedMemberIds: input.selectedMemberIds,
      allowMatching: input.allowMatching,
      version: 1,
      status: 'active',
      isBusy: false,
      createdAt: nowIso,
      updatedAt: nowIso,
    }

    mockActivities.push(newActivity)
    return newActivity
  }

  return apiClient<Activity>(`/api/v1/households/${input.householdId}/planner/activities`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

/**
 * Updates an existing activity with version conflict check.
 */
export async function updateActivity(
  id: string,
  input: UpdateActivityInput,
  version: number
): Promise<Activity> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    // Dev-only conflict test trigger: active ONLY when import.meta.env.DEV and USE_MOCKS are true
    if (import.meta.env.DEV && input.title?.toLowerCase().startsWith('conflict-test')) {
      throw new ApiError(
        'Someone else updated this activity while you were editing it. Please reload to see the latest changes.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }

    const idx = mockActivities.findIndex((a) => a.id === id)
    if (idx === -1) {
      throw new ApiError('Activity not found', { status: 404 })
    }

    const current = mockActivities[idx]
    if (current.version !== version) {
      throw new ApiError(
        'Someone else updated this activity while you were editing it. Please reload to see the latest changes.',
        {
          status: 409,
          detail: 'stale_version',
        }
      )
    }

    const updated: Activity = {
      ...current,
      ...(input.title !== undefined ? { title: input.title.trim() } : {}),
      ...(input.description !== undefined ? { description: input.description.trim() } : {}),
      ...(input.desiredResponsibleMemberId !== undefined ? { desiredResponsibleMemberId: input.desiredResponsibleMemberId } : {}),
      ...(input.acceptedAssigneeId !== undefined ? { acceptedAssigneeId: input.acceptedAssigneeId } : {}),
      ...(input.timing !== undefined ? { timing: input.timing } : {}),
      ...(input.durationMinutes !== undefined ? { durationMinutes: input.durationMinutes } : {}),
      ...(input.priority !== undefined ? { priority: input.priority } : {}),
      ...(input.flexibility !== undefined ? { flexibility: input.flexibility } : {}),
      ...(input.location !== undefined ? { location: input.location.trim() || undefined } : {}),
      ...(input.visibility !== undefined ? { visibility: input.visibility } : {}),
      ...(input.selectedMemberIds !== undefined ? { selectedMemberIds: input.selectedMemberIds } : {}),
      ...(input.allowMatching !== undefined ? { allowMatching: input.allowMatching } : {}),
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }

    mockActivities[idx] = updated
    return updated
  }

  return apiClient<Activity>(`/api/v1/planner/activities/${id}`, {
    method: 'PUT',
    headers: { 'If-Match': String(version) },
    body: JSON.stringify(input),
  })
}

/**
 * Marks an activity as completed with optimistic version check.
 */
export async function completeActivity(id: string, version: number): Promise<Activity> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const idx = mockActivities.findIndex((a) => a.id === id)
    if (idx === -1) {
      throw new ApiError('Activity not found', { status: 404 })
    }

    const current = mockActivities[idx]
    if (current.version !== version) {
      throw new ApiError('Activity was modified concurrently', { status: 409 })
    }

    const updated: Activity = {
      ...current,
      status: 'completed',
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }

    mockActivities[idx] = updated
    return updated
  }

  return apiClient<Activity>(`/api/v1/planner/activities/${id}/complete`, {
    method: 'POST',
    body: JSON.stringify({ version }),
  })
}

/**
 * Cancels an activity with optimistic version check.
 */
export async function cancelActivity(id: string, version: number): Promise<Activity> {
  if (getUseMocks()) {
    if (mockSimulateFailure) {
      throw new ApiError('Service unavailable', { status: 503 })
    }

    const idx = mockActivities.findIndex((a) => a.id === id)
    if (idx === -1) {
      throw new ApiError('Activity not found', { status: 404 })
    }

    const current = mockActivities[idx]
    if (current.version !== version) {
      throw new ApiError('Activity was modified concurrently', { status: 409 })
    }

    const updated: Activity = {
      ...current,
      status: 'cancelled',
      version: current.version + 1,
      updatedAt: new Date().toISOString(),
    }

    mockActivities[idx] = updated
    return updated
  }

  return apiClient<Activity>(`/api/v1/planner/activities/${id}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ version }),
  })
}
