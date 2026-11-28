import { listHomeAirActions, listHomeAirFilters, calculateFilterStatus } from '../../api/homeAir'
import { ApiError } from '../../api/client'

export interface HomeAirCounts {
  householdId: string
  todoActions: number
  dueFilters: number
}

type CountsListener = (counts: HomeAirCounts | null) => void

let currentCounts: HomeAirCounts | null = null
let activeHouseholdId: string | null = null
let requestGeneration = 0
const listeners = new Set<CountsListener>()
const unsupportedHouseholds = new Set<string>()

function emitCounts(next: HomeAirCounts | null) {
  currentCounts = next
  listeners.forEach((listener) => listener(next))
}

export function clearHomeAirCounts(): void {
  requestGeneration += 1
  activeHouseholdId = null
  emitCounts(null)
}

export function subscribeHomeAirCounts(listener: CountsListener): () => void {
  listeners.add(listener)
  listener(currentCounts)
  return () => {
    listeners.delete(listener)
  }
}

export function notifyHomeAirChanged(householdId?: string): void {
  const target = householdId || activeHouseholdId
  if (target) {
    void refreshHomeAirCounts(target)
  }
}

export async function refreshHomeAirCounts(householdId: string): Promise<HomeAirCounts | null> {
  if (!householdId || householdId === 'default') {
    clearHomeAirCounts()
    return null
  }

  if (unsupportedHouseholds.has(householdId)) {
    const emptyCounts: HomeAirCounts = { householdId, todoActions: 0, dueFilters: 0 }
    if (activeHouseholdId !== householdId || !currentCounts) {
      activeHouseholdId = householdId
      emitCounts(emptyCounts)
    }
    return emptyCounts
  }

  // Clear stale counts immediately when switching households
  if (activeHouseholdId !== householdId) {
    activeHouseholdId = householdId
    emitCounts(null)
  }

  const gen = ++requestGeneration

  try {
    const [actions, filters] = await Promise.all([
      listHomeAirActions(householdId),
      listHomeAirFilters(householdId),
    ])

    // Drop late responses from a previous household or superseded request
    if (gen !== requestGeneration || activeHouseholdId !== householdId) {
      return null
    }

    const todoActions = actions.filter((a) => a.status === 'todo').length
    const dueFilters = filters.filter((f) => {
      const calc = calculateFilterStatus(f.installedDate, f.intervalDays)
      return calc.status === 'overdue' || calc.status === 'due_soon'
    }).length

    const nextCounts: HomeAirCounts = { householdId, todoActions, dueFilters }
    emitCounts(nextCounts)
    return nextCounts
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      unsupportedHouseholds.add(householdId)
    }
    if (gen === requestGeneration && activeHouseholdId === householdId) {
      const emptyCounts: HomeAirCounts = { householdId, todoActions: 0, dueFilters: 0 }
      emitCounts(emptyCounts)
      return emptyCounts
    }
    return null
  }
}

export function getCachedHomeAirCounts(): HomeAirCounts | null {
  return currentCounts
}
