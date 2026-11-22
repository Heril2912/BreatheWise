# Phase 1C.3 Handoff: Managed Child Profiles, Guardianship & Privacy Preferences

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1C.3 (Completes Iteration 1, Phase 1C)  
**Completed**: 22 November 2026  
**Status**: Implemented, Verified & Fully Tested — Ready for Iteration 2 (Domain Features)

---

## 1. Executive Summary

Phase 1C.3 completes the BreatheWise foundation lifecycle by delivering:
1. **Managed Child Profiles**: Children receive managed profiles, not login accounts. They receive no passwords, recovery codes, sessions, or invitation tokens. Only minimal attributes (opaque ID, household ID, display name, optional broad age group) are persisted. No sensitive personal data (exact birthdates, addresses, medical records, notes, live tracking, photos) is collected.
2. **Explicit Guardianship Lifecycle**:
   - Guardianship is an application relationship held by active adult members; it is never assigned solely due to an administrator role.
   - Atomic creation: an active adult creating a child profile explicitly confirms management and becomes the initial guardian atomically.
   - Proposing guardians requires server-verified password re-authentication.
   - Proposed adults receive a minimal review (proposing guardian display name, child display name; no private notes or extra profile data) and must explicitly accept while authenticated.
   - Guarded departure/relinquish: The sole active guardian of an active child profile cannot relinquish guardianship, leave the household, or be removed by an administrator until another guardian accepts or the profile is archived. Non-guardian administrators receive generic dependency error messages to prevent data leakage.
   - Archiving: Requires active guardian authority, version concurrency checking, and password re-authentication. Hides the profile from active lists and cancels pending invitations without claiming permanent data deletion.
3. **Household Privacy Preferences**:
   - Authenticated per-household defaults for each adult.
   - Detail visibility: `private` (default), `selected_adults` (validated against active adults in the same household), or `household`.
   - `allow_matching`: `false` by default (opt-in only for future sustainable journey matching).
   - `allow_busy_time`: `false` by default (opt-in only for future calendar busy-time coordination).
   - Visibility, matching, and busy-time permissions remain completely independent.
   - Concurrency version control protects against silent overwrites.

---

## 2. Files and Migrations Changed

### Backend Files
- [`backend/app/modules/households/models.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/households/models.py):
  - Added models: `ChildProfile`, `GuardianRelationship`, `GuardianInvitation`, `PrivacyPreference`.
- [`backend/alembic/versions/df0df20b011a_create_child_profiles_guardians_and_.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/alembic/versions/df0df20b011a_create_child_profiles_guardians_and_.py):
  - Created tables `child_profiles`, `guardian_relationships`, `guardian_invitations`, `privacy_preferences` with appropriate indexes and foreign keys.
- [`backend/app/modules/households/schemas.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/households/schemas.py):
  - Added request/response schemas for child profile creation, updating, archiving, guardian proposals, invitation review/response, guardianship relinquishment, and privacy preferences.
- [`backend/app/modules/households/service.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/households/service.py):
  - Implemented business logic and transactional checks for child profiles, guardian invitations, last-guardian protection, and privacy preferences.
  - Updated `remove_member` and `leave_household` with `_verify_no_sole_guardianship_conflict` and `_deactivate_guardianships_and_invitations`.
- [`backend/app/modules/households/router.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/households/router.py):
  - Exposed REST endpoints with authentication, CSRF checks, and `Cache-Control: no-store, no-cache, private`.
- [`backend/tests/test_child_profiles_and_privacy.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_child_profiles_and_privacy.py):
  - Added 4 integration test suites covering atomic child creation, isolation, guardian proposal reauth, minimal invitation review, last-guardian protection, leave/removal blocking, and privacy preferences concurrency.

### Frontend Files
- [`frontend/src/api/households.ts`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/api/households.ts):
  - Added API client functions for child profiles, guardian invitations, guardianship relinquishment, and privacy preferences.
- [`frontend/src/features/household/ManagedProfilesSection.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/ManagedProfilesSection.tsx):
  - New component embedded in both Admin and Member dashboards displaying authorized managed child profiles, create profile form, guardian management panel, and pending invitation review.
- [`frontend/src/features/household/HouseholdPrivacyModal.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/HouseholdPrivacyModal.tsx):
  - Accessible modal accessible from the account dropdown to view and configure personal household privacy preferences.
- [`frontend/src/features/household/HouseholdShell.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/HouseholdShell.tsx):
  - Added "Household privacy" option in the account dropdown menu and mounted `HouseholdPrivacyModal`.
- [`frontend/src/features/household/AdminDashboardPage.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/AdminDashboardPage.tsx) & [`frontend/src/features/household/MemberDashboardPage.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/MemberDashboardPage.tsx):
  - Integrated `ManagedProfilesSection` and passed member context to `HouseholdShell`.

---

## 3. Endpoints & Permissions Summary

All endpoints are mounted under `/api/v1`:

| Method | Endpoint | Description | Permissions & Invariants |
| :--- | :--- | :--- | :--- |
| `GET` | `/households/{hh_id}/children` | List accessible child profiles | Caller must be an active adult guardian of the child. Non-guardians get empty list. |
| `POST` | `/households/{hh_id}/children` | Create child profile + guardian | Active adult member in household; must confirm management. Atomically assigns guardian. |
| `GET` | `/households/{hh_id}/children/{c_id}` | Read child details & guardians | Active guardian only; 404 for non-guardians and non-members. |
| `PATCH` | `/households/{hh_id}/children/{c_id}` | Update child profile | Active guardian only; optimistic concurrency via version check. |
| `POST` | `/households/{hh_id}/children/{c_id}/archive` | Archive child profile | Active guardian only; server-verified password reauth; cancels pending invitations. |
| `POST` | `/households/{hh_id}/children/{c_id}/guardians/propose` | Propose another guardian | Active guardian only; server-verified password reauth; target must be active adult in household. |
| `POST` | `/households/{hh_id}/children/{c_id}/guardians/invitations/{inv_id}/cancel` | Cancel guardian invitation | Proposing guardian only. |
| `GET` | `/households/{hh_id}/guardian-invitations/pending` | List pending guardian invites | Returns invitations proposed to current adult; displays minimal info (proposer name, child name). |
| `POST` | `/households/{hh_id}/guardian-invitations/{inv_id}/respond` | Accept or decline invite | Target adult only; re-validates child status, proposer guardianship, and membership. |
| `POST` | `/households/{hh_id}/children/{c_id}/guardians/relinquish` | Relinquish own guardianship | Active guardian only; password reauth; blocked if sole active guardian of active child. |
| `GET` | `/households/{hh_id}/privacy-preferences` | Get personal privacy settings | Authenticated member only; returns own settings for this household. |
| `PUT` | `/households/{hh_id}/privacy-preferences` | Update privacy settings | Authenticated member only; validates selected adult IDs; optimistic concurrency via version check. |

---

## 4. Guardian Invariants & Membership Integration

1. **Sole Guardian Protection**:
   - If an adult is the sole active guardian of any active child profile in the household, they cannot relinquish guardianship (`409 Conflict`), leave the household (`409 Conflict`), or be removed by an administrator (`409 Conflict`).
   - For administrators attempting to remove the guardian, a generic error message ("Member has active dependencies in this household and cannot be removed") is returned without exposing child names or details.
   - For the departing adult, explicit instructions indicate that another guardian must accept or the child profile must be archived.
2. **Archiving Invariant**:
   - Archiving requires password re-authentication and guardian status.
   - Once archived, sole-guardian restrictions for leaving/removing are resolved because the profile is no longer active.
3. **Role Decoupling**:
   - Demoting an administrator to member retains their guardianship relationships.
   - Promoting a member to administrator does not grant guardianship.

---

## 5. Verification Results

- **Backend Pytest**:
  ```bash
  cd backend && ./.venv/bin/pytest -v
  ```
  Result: **34 passed**, 1 warning in 11.34s.
- **Backend Linting**:
  ```bash
  cd backend && ./.venv/bin/ruff check . && ./.venv/bin/ruff format --check .
  ```
  Result: **All checks passed!** 32 files formatted.
- **Database Migration**:
  ```bash
  cd backend && ./.venv/bin/alembic upgrade head
  ```
  Result: Applied `df0df20b011a_create_child_profiles_guardians_and_privacy_preferences_tables` to PostgreSQL `breathewise`.
- **Frontend Linting & Build**:
  ```bash
  cd frontend && npm run lint && npm run build
  ```
  Result: **0 errors, 0 warnings** across 22 files. Production bundle built in 69ms.

---

## 6. Manual Test Verification Steps

1. **Start Services**:
   - Backend: `cd backend && ./.venv/bin/uvicorn app.main:app --port 8000`
   - Frontend: `cd frontend && npm run dev`
2. **Child Profile Creation & Isolation**:
   - Sign in as Adult A (Administrator) and create household "Sharma Residence".
   - Invite Adult B (Member); Adult B accepts invitation.
   - Adult B navigates to "Managed child profiles" section on `/dashboard` and clicks "Add child profile".
   - Enter display name "Aarav", age group "Child", check management confirmation, and save.
   - Adult B sees "Aarav" in their managed profiles list.
   - Sign in as Adult A on another browser / incognito tab: Adult A sees 0 managed profiles and cannot view Aarav's details (data isolation confirmed).
3. **Guardianship Proposal & Acceptance**:
   - As Adult B, click "Manage Profile & Guardians" on Aarav.
   - In "Propose another adult member as guardian", select Adult A and enter Adult B's password. Submit proposal.
   - Switch to Adult A: on the dashboard, a blue banner appears: "Guardian invitations pending your response (1) — Aarav, proposed by Adult B".
   - Adult A clicks "Accept".
   - Adult A now sees Aarav in their managed child profiles list and can manage details.
4. **Sole Guardian & Leave Protection**:
   - Create a second child profile "Diya" as Adult B only.
   - Adult B attempts to leave the household via account menu -> "Leave household".
   - System displays: "You are the sole active guardian for a managed child profile in this household. Another active adult member must accept guardianship, or the profile must be archived, before you can leave the household."
   - Adult B clicks "Manage Profile & Guardians" -> "Archive child profile", enters password, and archives Diya.
   - Adult B can now leave the household without conflict.
5. **Privacy Preferences**:
   - Open the account dropdown in the top bar -> click "Household privacy".
   - Note defaults: Private, Matching Off, Busy-time Off.
   - Select "Selected adults" -> check Adult A. Toggle "Allow future journey matching".
   - Click "Save Preferences". Re-open the modal: changes persist.

---

## 7. Temporary Password Policy Notice

- **Temporary development password setting**: Password length validation currently permits testing passwords as configured during Phase 1A/1B (`MIN_PASSWORD_LENGTH = 8` in backend configuration and frontend policy).
- **Production release requirement**: Before release, conduct a full review of password entropy, rate limiting, and complexity rules to ensure release-readiness.

---

## 8. Completion Confirmation

Iteration 1, Phase 1C is now fully complete (Phase 1C.1, 1C.2, and 1C.3).
No legal guardianship verification, AI consent, or domain feature scheduling is simulated or claimed. Foundation lifecycle invariants are secured and verified. Ready for Iteration 2.
