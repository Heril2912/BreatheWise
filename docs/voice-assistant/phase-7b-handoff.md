# Phase 7B Handoff: Household Home Navigation, Authoritative Activity Browsing & Manual Management (7B.1 – 7B.2)

## 1. Consolidated Scope (7B.1 – 7B.2)
- **7B.1 (Navigation, Home Overview & Browsing)**:
  - Added `Activities` (`/activities`), `Conversation` (`/assistant/conversation`), and secondary `Assistant tools` (`/assistant/tools`) to `HouseholdShell.tsx` (desktop + mobile drawer) and `App.tsx`.
  - Replaced `TypedAssistantSection` on `AdminDashboardPage.tsx` and `MemberDashboardPage.tsx` with `HomePlanningOverview.tsx` (daily-use actions + 4-item real activity preview).
  - Built `ActivitiesPage.tsx` + `ActivitiesPage.css` with debounced title search (`q`), status filter, date presets (`All dates`, `Today`, `Tomorrow`, `Upcoming`, `Unscheduled`), honest `Previous`/`Next` pagination, and an accessible detail drawer (`fetchActivityDetail`).
- **7B.2 (Manual Create, Edit & Cancel)**:
  - Added `createActivity` (with `Idempotency-Key`), `updateActivity` (with `expected_version` and `clear_fields`), and `cancelActivity` (`PATCH` with `status: 'cancelled'`) in `frontend/src/api/assistant.ts`.
  - Added **Add activity**, **Edit**, and **Cancel activity** (with `"Cancel this activity?"` confirmation) to `ActivitiesPage.tsx`, preserving drafts on errors and refreshing the list/detail after commit.

## 2. Checks Executed & Observed Results
- `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded.
- `cd frontend && npm run lint` (`oxlint src`) → `0 errors`.
- Live browser walkthrough (create → edit → refresh → cancel at 390px and 1440px) remains pending.

## 3. Phase 7C Entry Requirements
- Authoritative activity browsing and manual CRUD are complete and build/lint clean; **Phase 7C** (reliable spoken activity queries) can now proceed.
