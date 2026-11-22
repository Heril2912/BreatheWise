# BreatheWise Phase 1E.1 Handoff: Reliable Frontend Data Fetching, State Isolation, and Refresh Behavior

**Date**: 2026-11-22  
**Branch**: `main`  
**Status**: Verified & Completed  

---

## 1. Concrete Problems Found and Addressed

1. **Dual/Inconsistent Fetch Layer**:
   - `auth.ts` and `households.ts` previously maintained duplicate, non-standardized internal `request<T>()` implementations.
   - Neither supported `AbortSignal` for cancellation, structured network timeout guards, or empty 204 HTTP status detection.
   - *Fix*: Created unified `client.ts` (`apiClient<T>()`) providing consistent timeout budgets (15s default), AbortSignal cancellation chaining, CSRF token attachment for state-modifying requests, and safe non-JSON 204 handling.
2. **Context Switching Race Conditions**:
   - Switching households rapidly could cause delayed async responses from the previous household to arrive late and overwrite the newly selected household's directory or dashboard state.
   - *Fix*: Implemented request generation counters (`reqGen.current`) and active `AbortController` cancellation across `App.tsx`, `AdminDashboardPage.tsx`, `MemberDashboardPage.tsx`, and `ManagedProfilesSection.tsx`. Older responses and aborted fetches are immediately discarded.
3. **State Contamination Across Households**:
   - When switching households, previous member directories or guardian proposals lingered until the next fetch finished.
   - *Fix*: Immediate clearing of household-specific state (`setHouseholdMembers([])`, etc.) upon user context transition.
4. **Distinction Between Cancellation and Failure**:
   - Aborting an in-flight fetch when navigating away or switching contexts could be misinterpreted as a server failure.
   - *Fix*: `ApiError` distinguishes `isAborted`, `isTimeout`, and `isNetworkError`, ensuring user-facing error banners are not rendered for intentional cancellations.
5. **Fixture Isolation Verification**:
   - Verified that `?fixture=1` inspection query parameters are strictly guarded by `import.meta.env.DEV`. In production bundles, the parameter is ignored, preventing unauthorized bypass of server session and role verification.

---

## 2. Files Changed

1. `frontend/src/api/client.ts` *(new)*:
   - Unified fetch client with structured error typing (`ApiError`), finite request deadlines (15s), CSRF injection, caller signal chaining, and empty response handling.
2. `frontend/src/api/auth.ts`:
   - Refactored to delegate all network calls to `apiClient`. Added `signal?: AbortSignal` to all endpoints.
3. `frontend/src/api/households.ts`:
   - Refactored to delegate all network calls to `apiClient`. Added `signal?: AbortSignal` to all endpoints.
4. `frontend/src/app/App.tsx`:
   - Added generation tracking (`contextReqGen`, `memberReqGen`) to prevent race conditions during session verification, context refresh, and household switching.
   - Immediately flushes previous member lists upon switching households.
5. `frontend/src/features/household/AdminDashboardPage.tsx`:
   - Added request generation guards and `AbortController` cancellation for invitation loading.
6. `frontend/src/features/household/MemberDashboardPage.tsx`:
   - Added request generation guards and `AbortController` cancellation for guardian proposals checking.
7. `frontend/src/features/household/ManagedProfilesSection.tsx`:
   - Added request generation guards and `AbortController` cancellation for child profile and guardian invitation parallel queries.
8. `docs/iteration-1/phase-1e.1-handoff.md` *(new)*:
   - Complete technical record of Phase 1E.1 improvements.

---

## 3. Data Ownership & Scope Map

| Resource | Scope / Ownership | Request Owner | Refresh Trigger | Affecting Mutations |
| :--- | :--- | :--- | :--- | :--- |
| **User Session** (`/me`) | User authentication generation | `App.tsx` | Initial mount, login, registration, logout | Login, logout, logout-all, password change |
| **Household Contexts** (`/me/households`) | User | `App.tsx` | App load, household create/join/leave | Household creation, join, leave |
| **Member Directory** (`/households/:id/members`) | User + Active Household | `App.tsx` | Household selection, member changes | Role promotion/demotion, member removal, leave |
| **Household Invitations** (`/households/:id/invitations`) | Administrator + Active Household | `AdminDashboardPage` | Initial load, invite creation, revoke | Create invitation, revoke invitation |
| **Managed Child Profiles** (`/households/:id/children`) | Guardian + Active Household | `ManagedProfilesSection` | Section mount, profile mutations | Child profile creation, update, archive, guardian change |
| **Guardian Invitations** (`.../pending`) | Adult Member + Active Household | `MemberDashboardPage`, `ManagedProfilesSection` | Mount, guardian response | Propose guardian, accept/decline guardian proposal |
| **Privacy Preferences** (`.../privacy-preferences`) | User + Active Household | `HouseholdPrivacyModal` | Modal open | Update privacy preferences |

---

## 4. Freshness, Retry & Cancellation Rules

- **Cancellation**:
  - Every component issuing server queries binds to an `AbortController`.
  - When the component unmounts, or when `householdId` changes, the active controller is aborted immediately.
  - Abort errors are caught and silently suppressed without triggering false error notifications.
- **Race Safety**:
  - Incrementing generation references (`currentGen = ++reqGen.current`) ensure that if an older request finishes after a newer one was initiated, its payload is ignored.
- **Read Retries**:
  - Read failures provide explicit user-initiated **"Retry"** buttons. Automated background retries are bounded and never execute on 401/403 permission errors.
- **Mutation Safety**:
  - Form submit buttons are disabled while `isSubmitting`/`isCreating` is true, preventing accidental double-submissions.
  - Plaintext tokens, passwords, and recovery codes are never cached in shared stores or persisted to browser storage.

---

## 5. Targeted Refresh After Mutations

- **Invitation Creation / Revocation**: Re-fetches only `getInvitations(activeHouseholdId)`, leaving shell and profile data untouched.
- **Child Profile Mutation**: Re-fetches only `getChildProfiles(activeHouseholdId)` and pending guardian proposals via `loadData()`.
- **Member Role / Removal**: Triggers `onMembersChanged()`, re-fetching only the active household's member list and context.
- **Household Selection**: Re-fetches only `getHouseholdMembers(newHouseholdId)`; immediately clears stale member state during transition.

---

## 6. Fixture Isolation Findings

- Inspection confirmed that `?fixture=1` routes are strictly wrapped in:
  ```typescript
  if (import.meta.env.DEV && window.location.search.includes('fixture=1')) { ... }
  ```
- Vite treeshakes or disables `import.meta.env.DEV` in production builds (`npm run build`), ensuring that production users cannot bypass live server authentication or permissions by appending `?fixture=1`.

---

## 7. Verification Results

- **Frontend Typecheck & Production Build**: `cd frontend && npm run build` (`tsc -b && vite build`) — **Success** (41 modules, 0 errors in 69ms).
- **Frontend Linter**: `cd frontend && npm run lint` (`oxlint src`) — **0 errors, 0 warnings** across 23 files.
- **Backend Linter & Formatter**: `ruff check . && ruff format --check .` — **All checks passed**.
- **Backend Test Suite**: `pytest -v` — **34 passed** in 11.18s.

---

## 8. Remaining Iteration 1 Work

- **Phase 1E.2**: Backend query efficiency and authorization checks consolidation.
- **Phase 1E.3**: Client/Server latency and caching audits.

> [!IMPORTANT]
> **Temporary Password Policy Release Reminder**:
> The development password minimum length of 8 characters (`MIN_PASSWORD_LENGTH = 8`) in `frontend/src/shared/passwordPolicy.ts` and `backend/app/core/config.py` remains active for testing. It must be reviewed and restored to production-grade requirements prior to public release.
