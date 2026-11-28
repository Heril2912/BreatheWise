import { useEffect, useState } from 'react'
import { FIXTURE_CURRENT_USER } from '../../api/planner'
import { type MemberDirectoryEntry } from '../../api/households'
import {
  type SharedHouseholdContext,
  type SharedUserContext,
} from '../household/HouseholdShell'
import { type ActivityFormPrefill } from './ActivityFormModal'
import { DailyAgendaView } from './DailyAgendaView'

interface PlannerPageProps {
  onNavigate: (route: string) => void
  household?: SharedHouseholdContext
  availableHouseholds?: SharedHouseholdContext[]
  onSelectHousehold?: (householdId: string) => void
  currentUser?: SharedUserContext
  members?: MemberDirectoryEntry[]
  onSignOut?: () => void
  isFixture?: boolean
}

export const PLANNER_DRAFT_STORAGE_KEY = 'bw_planner_draft_handoff'

interface ScopedDraftHandoff {
  householdId?: string
  userId?: string
  prefill: ActivityFormPrefill
}

export function PlannerPage({
  onNavigate,
  household = { id: 'hh-sharma-123', name: 'Household', timezone: 'UTC' },
  availableHouseholds = [],
  onSelectHousehold,
  currentUser = FIXTURE_CURRENT_USER,
  members = [],
  onSignOut,
}: PlannerPageProps) {
  const [formPrefill] = useState<ActivityFormPrefill | null>(() => {
    if (typeof window === 'undefined') return null
    try {
      const stored = sessionStorage.getItem(PLANNER_DRAFT_STORAGE_KEY)
      if (!stored) return null
      const parsed = JSON.parse(stored) as ScopedDraftHandoff | ActivityFormPrefill
      if ('prefill' in parsed) {
        if (
          (parsed.householdId && parsed.householdId !== household.id) ||
          (parsed.userId && parsed.userId !== currentUser.id)
        ) {
          return null
        }
        return parsed.prefill
      }
      return parsed as ActivityFormPrefill
    } catch {
      return null
    }
  })

  useEffect(() => {
    try {
      sessionStorage.removeItem(PLANNER_DRAFT_STORAGE_KEY)
      if (window.location.search.includes('draft=1')) {
        const url = new URL(window.location.href)
        url.searchParams.delete('draft')
        window.history.replaceState({}, '', url.pathname + (url.search ? url.search : ''))
      }
    } catch {
      // ignore storage errors
    }
  }, [])

  return (
    <DailyAgendaView
      mode="schedule"
      onNavigate={onNavigate}
      household={household}
      availableHouseholds={availableHouseholds}
      onSelectHousehold={onSelectHousehold}
      currentUser={currentUser}
      members={members}
      onSignOut={onSignOut}
      initialPrefill={formPrefill}
    />
  )
}
