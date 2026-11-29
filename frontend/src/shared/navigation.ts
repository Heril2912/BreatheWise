export type PrimaryDestinationId = 'overview' | 'assistant' | 'planner' | 'household'

export type WorkspaceNavId =
  | PrimaryDestinationId
  | 'members'
  | 'profiles'
  | 'privacy'

export interface PrimaryDestinationMeta {
  id: PrimaryDestinationId
  label: string
  route: string
  pageTitle: string
}

export const PRIMARY_DESTINATIONS: readonly PrimaryDestinationMeta[] = [
  { id: 'overview', label: 'Home', route: '/', pageTitle: 'Overview' },
  { id: 'assistant', label: 'Assistant', route: '/assistant', pageTitle: 'Assistant' },
  { id: 'planner', label: 'Schedule', route: '/planner', pageTitle: 'Planner' },
  { id: 'household', label: 'Household', route: '/household', pageTitle: 'Household' },
] as const

// Compatibility targets for retired URLs; omitted from visible navigation menus.
export const RETIRED_DESTINATION_ALIASES: Readonly<Record<string, string>> = {
  '/journeys': '/dashboard',
  '/home-air': '/dashboard',
  '/assistant/tools': '/assistant',
  '/activities': '/planner',
}

export const POST_LOGIN_WORKSPACE_PATHS: ReadonlySet<string> = new Set([
  '/planner',
  '/activities',
  '/assistant',
  '/assistant/conversation',
  '/assistant/tools',
])

export function isProtectedWorkspacePath(path: string): boolean {
  return (
    path.startsWith('/onboarding') ||
    path.startsWith('/household') ||
    path === '/dashboard' ||
    path.startsWith('/assistant') ||
    path === '/planner' ||
    path === '/activities' ||
    path === '/journeys' ||
    path === '/home-air'
  )
}

export function resolveWorkspaceNavTitle(nav: WorkspaceNavId, explicit?: string): string {
  if (explicit) return explicit
  const primary = PRIMARY_DESTINATIONS.find((dest) => dest.id === nav)
  if (primary) return primary.pageTitle
  switch (nav) {
    case 'members':
      return 'Household'
    case 'profiles':
      return 'Profiles'
    case 'privacy':
      return 'Privacy'
    default:
      return 'Overview'
  }
}
