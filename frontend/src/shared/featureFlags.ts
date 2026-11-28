/**
 * Central Feature Mock Flags
 *
 * Checks per-feature environment variables (VITE_MOCK_*),
 * falling back to VITE_USE_MOCKS if the per-feature switch is unset.
 *
 * In DEV mode, requests with ?fixture=1 in the URL always force mock mode
 * so fixture demos and inspection continue to function.
 */

function isFixtureParamPresent(): boolean {
  if (typeof window === 'undefined') return false
  return Boolean(import.meta.env.DEV && window.location.search.includes('fixture=1'))
}

function resolveMockFlag(envValue: string | undefined, fallbackEnv: string | undefined): boolean {
  if (isFixtureParamPresent()) {
    return true
  }
  if (envValue !== undefined && envValue !== '') {
    return envValue === 'true'
  }
  if (fallbackEnv !== undefined && fallbackEnv !== '') {
    return fallbackEnv === 'true'
  }
  return false
}

export function isPlannerMocked(): boolean {
  return resolveMockFlag(import.meta.env.VITE_MOCK_PLANNER, import.meta.env.VITE_USE_MOCKS)
}

export function isAssistantMocked(): boolean {
  return resolveMockFlag(import.meta.env.VITE_MOCK_ASSISTANT, import.meta.env.VITE_USE_MOCKS)
}

export function isJourneysMocked(): boolean {
  return resolveMockFlag(import.meta.env.VITE_MOCK_JOURNEYS, import.meta.env.VITE_USE_MOCKS)
}

export function isHomeAirMocked(): boolean {
  return resolveMockFlag(import.meta.env.VITE_MOCK_HOME_AIR, import.meta.env.VITE_USE_MOCKS)
}
