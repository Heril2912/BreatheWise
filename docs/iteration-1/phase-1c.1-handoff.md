# Phase 1C.1 Handoff: Persistent Household Creation, Context & Live Dashboard

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1C.1 (Follows Phase 1B)  
**Completed**: 22 November 2026  
**Status**: Implemented, Verified & Fully Tested — Ready for Phase 1C.2 (Invitations & Acceptance)

---

## 1. Executive Summary

Phase 1C.1 delivers persistent household creation, transactional administrator membership assignment, active household context resolution, authorized member directory retrieval, live administrator/member dashboard binding, and multi-household selection.

### Key Deliverables:
1. **Persistent Household & Membership Models**:
   - `households` table: Opaque UUID, validated name (max 120 chars), validated IANA time zone identifier (via Python `zoneinfo`), created/updated timestamps.
   - `memberships` table: Opaque UUID, `household_id` (FK), `user_id` (FK), `role` (`administrator` or `member`), `status` (`active` or `inactive`), created/updated timestamps. Unique constraint on `(household_id, user_id)`.
   - `household_creation_idempotency` table: Opaque UUID, `user_id` (FK), `idempotency_key`, `payload_hash` (SHA-256), `household_id` (FK), `created_at`. Unique constraint on `(user_id, idempotency_key)`.
   - Created via reviewed Alembic migration `43fad384e8a0_create_household_and_membership_tables.py` and applied to the BreatheWise development database (`breathewise`).
2. **Transactional Creation & Idempotency**:
   - `POST /api/v1/households`: Authenticated adult creates a household. Transaction creates both the household and an active `administrator` membership for the caller.
   - Idempotency key support via `Idempotency-Key` header: Repeating identical requests safely returns the existing created household; reusing the key with a different payload produces HTTP 409 Conflict.
3. **Household Context & Authorization**:
   - `GET /api/v1/me/households`: Returns active household summaries and roles for the authenticated caller.
   - `GET /api/v1/households/{household_id}`: Authorizes active membership before returning household summary. Non-members/inactive members receive 404 (preventing household enumeration).
   - `GET /api/v1/households/{household_id}/members`: Returns permitted adult member directory entries (`user_id`, `display_name`, `role`, `is_current_user`). Never exposes emails, password hashes, or session tokens.
4. **UI Integration**:
   - Removed the "← Back to sign in" button from `OnboardingChoicePage` ("Bring your household together").
   - Connected `CreateHouseholdPage` to real API with automatic browser time zone detection, client-side/server-side IANA validation, and idempotency protection.
   - `App.tsx` dynamically resolves active household memberships on mount or post-login. Authenticated adults with active households land on their live dashboard; adults without a household land on onboarding.
   - `AdminDashboardPage` renders real household name, timezone, current user identity, and live member directory.
   - In `HouseholdShell`, added multi-household dropdown selector when the adult belongs to more than one household.

---

## 2. Endpoints Implemented

All endpoints are mounted under `/api/v1`:

| Method | Endpoint | Description | Auth Required | CSRF Checked | Idempotency |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/households` | Transactionally creates household + admin membership | Yes (`bw_session`) | Yes (`X-CSRF-Token`) | Supported (`Idempotency-Key`) |
| `GET` | `/me/households` | Returns caller's active household summaries | Yes (`bw_session`) | No | N/A |
| `GET` | `/households/{household_id}` | Returns authorized household summary | Yes (`bw_session`) | No | N/A |
| `GET` | `/households/{household_id}/members` | Returns permitted adult member directory | Yes (`bw_session`) | No | N/A |

---

## 3. Database Schema & Migration

### Alembic Migration
- File: [`backend/alembic/versions/43fad384e8a0_create_household_and_membership_tables.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/alembic/versions/43fad384e8a0_create_household_and_membership_tables.py)
- Applied to development database: `breathewise` on `127.0.0.1:5432`.

### Tables Created
1. `households`:
   - `id`: UUID (Primary Key)
   - `name`: VARCHAR(120), Not Null
   - `timezone`: VARCHAR(64), Not Null (Validated against IANA database)
   - `created_at`, `updated_at`: TIMESTAMP WITH TIME ZONE
2. `memberships`:
   - `id`: UUID (Primary Key)
   - `household_id`: UUID (Foreign Key `households.id` ON DELETE CASCADE, Indexed)
   - `user_id`: UUID (Foreign Key `users.id` ON DELETE CASCADE, Indexed)
   - `role`: VARCHAR(32), Not Null (`administrator` or `member`)
   - `status`: VARCHAR(32), Not Null (`active` or `inactive`)
   - `created_at`, `updated_at`: TIMESTAMP WITH TIME ZONE
   - Unique constraint: `uq_household_user` on `(household_id, user_id)`
   - Indexes: `ix_memberships_user_status` on `(user_id, status)`, `ix_memberships_household_status` on `(household_id, status)`
3. `household_creation_idempotency`:
   - `id`: UUID (Primary Key)
   - `user_id`: UUID (Foreign Key `users.id` ON DELETE CASCADE, Indexed)
   - `idempotency_key`: VARCHAR(128), Not Null
   - `payload_hash`: VARCHAR(64), Not Null (SHA-256)
   - `household_id`: UUID (Foreign Key `households.id` ON DELETE CASCADE)
   - `created_at`: TIMESTAMP WITH TIME ZONE
   - Unique constraint: `uq_user_idempotency_key` on `(user_id, idempotency_key)`

---

## 4. Verification & Test Outcomes

### Backend Automated Test Suite
Ran 22 pytest integration tests (`backend/tests/test_auth.py` + `backend/tests/test_households.py`):
- `test_unauthenticated_household_access_denied`: **PASSED** (401 on unauthenticated create/read).
- `test_create_household_atomic_and_admin_role`: **PASSED** (Atomic creation + admin membership + directory).
- `test_invalid_name_and_timezone_rejected`: **PASSED** (Rejects empty, >120 chars, and non-IANA timezones).
- `test_duplicate_names_allowed`: **PASSED** (Multiple households can have the same display name).
- `test_idempotent_creation_and_payload_conflict`: **PASSED** (Replays identical create; 409 on payload mismatch).
- `test_cross_household_privacy_and_isolation`: **PASSED** (Adult B receives 404 attempting to read Adult A's household/members).
- `test_inactive_membership_denied_access`: **PASSED** (Inactive membership loses read access).
- `test_member_directory_privacy`: **PASSED** (No emails, password hashes, or session tokens exposed).
- Plus all 14 Phase 1B auth test cases: **ALL PASSED**.

### Direct PostgreSQL Database Verification
- Verified end-to-end against PostgreSQL `breathewise` container on `localhost:5432`:
  - User registration -> household creation -> admin membership verification -> directory query -> cleanup.

### Frontend Type Check & Linter
- `npm run build`: `tsc -b && vite build` built cleanly in 52ms.
- `oxlint src`: **0 warnings and 0 errors** across 20 files.

---

## 5. Remaining Work for Next Subphases

1. **Phase 1C.2**:
   - Household invitations generation and token verification.
   - Invitation acceptance and revocation.
   - Joining a household using an active invitation code.
2. **Phase 1C.3**:
   - Child profile management without credentials.
   - Adult-child guardianship links.
   - Family calendar and privacy boundaries.
