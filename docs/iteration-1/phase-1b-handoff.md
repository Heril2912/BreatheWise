# Phase 1B Handoff: Persistent Adult Authentication & Secure Sessions

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1B (Follows Phase 1A.1–1A.5)  
**Completed**: 22 November 2026  
**Status**: Implemented, Verified & Fully Tested — Ready for Phase 1C (Household Persistence & Invitations)

---

## 1. Executive Summary

Phase 1B delivers persistent adult authentication, recovery code generation and atomic consumption, secure server-managed sessions with independent idle and absolute expiration, CSRF double-submit protection, constant-time verification, brute-force rate limiting, and seamless frontend integration across all entry points.

### Key Deliverables:
1. **Persistent Adult Identity**:
   - PostgreSQL schema with `users`, `sessions`, and `recovery_codes` tables created via reviewed Alembic migration (`6a1708d79bc1_create_identity_tables.py`).
   - Passwords hashed using **Argon2id** (`argon2-cffi` 25.1.0) with OWASP recommended parameters (`time_cost=3`, `memory_cost=65536`, `parallelism=4`).
   - Constant-time checks and dummy hash evaluation to protect against timing attacks and account enumeration.
2. **Recovery Codes**:
   - 10 distinct recovery codes issued per adult user upon registration (16 bytes entropy formatted as `XXXX-XXXX-XXXX-XXXX`).
   - Stored hashed via Argon2id. Single-use atomic consumption during recovery.
   - All active sessions are revoked immediately when an account is recovered or when codes are regenerated.
3. **Session Management & CSRF**:
   - 256-bit entropy random session tokens stored as SHA-256 hashes in database.
   - HttpOnly `bw_session` cookie with independent idle timeout (48 hours) and absolute timeout (14 days).
   - Double-submit CSRF protection with `bw_csrf` cookie and `X-CSRF-Token` header verification for mutating requests, along with request origin validation.
4. **Phase 1A Gaps Corrected**:
   - Live routes no longer default to synthetic members or "Sharma Residence".
   - Unauthenticated access to protected routes strictly redirects to `/login`.
   - Sign-out triggers real backend revocation via `POST /api/v1/auth/logout`.
   - Registration automatically presents the 10 real recovery codes using `RecoveryCodeCard`, calls acknowledgment, and automatically redirects to `/login` with the registered email prefilled into the login input.
   - Added `AccountSecurityModal` accessible from `HouseholdShell` allowing password update, recovery code regeneration, and sign out of all devices.

---

## 2. Phase 1A Gaps Audited and Resolved

| Gap Identified | Previous State | Phase 1B Resolution |
| :--- | :--- | :--- |
| **Synthetic Identities in Live Routes** | Live `/dashboard` defaulted to synthetic "Sharma Residence" / "Rajesh Sharma". | `/dashboard` routes unauthenticated users to `/login`. Authenticated adults without household context route honestly to `/onboarding/household`. Fixtures are isolated to `isFixture` in dev. |
| **Dead Sign Out Action** | "Sign out" in `HouseholdShell` only navigated to `/login` locally. | "Sign out" calls `POST /api/v1/auth/logout` to revoke the server session and clear auth cookies. |
| **Registration-Login Handoff** | Simulated callback without real session or recovery codes. | Calls `POST /api/v1/auth/register`, renders real 10 recovery codes, acknowledges them via `POST /api/v1/auth/recovery-codes/acknowledge`, and redirects to `/login?email=...` with prefilled email. |
| **Account Recovery** | Mock form with client-only validation. | Real endpoint `POST /api/v1/auth/recover` consuming single recovery code, rotating Argon2id password hash, and revoking all prior sessions. |
| **Account Security Controls** | No password change or code regeneration UI in product. | Created `AccountSecurityModal` in `HouseholdShell` for changing password, regenerating codes, and signing out of all devices. |

---

## 3. Endpoints Implemented

All endpoints are mounted under `/api/v1/auth`:

| Method | Endpoint | Description | Auth Required | CSRF Checked |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/csrf` | Returns CSRF token and sets `bw_csrf` cookie | No | No |
| `POST` | `/register` | Registers adult, generates 10 recovery codes, sets `bw_session` | No | No (Rate limited) |
| `POST` | `/login` | Authenticates user, sets `bw_session` cookie | No | No (Rate limited) |
| `GET` | `/me` | Checks session validity, idle and absolute timeouts, returns user profile | Yes (`bw_session`) | No |
| `POST` | `/logout` | Revokes current session and clears cookies | Yes (`bw_session`) | No |
| `POST` | `/logout-all` | Verifies password, revokes all user sessions, clears cookies | Yes (`bw_session`) | No |
| `POST` | `/password/change` | Verifies old password, updates Argon2id hash, revokes other sessions | Yes (`bw_session`) | Yes (`X-CSRF-Token`) |
| `POST` | `/recovery-codes/regenerate` | Verifies current password, invalidates old codes, returns 10 new codes | Yes (`bw_session`) | Yes (`X-CSRF-Token`) |
| `POST` | `/recovery-codes/acknowledge` | Marks current batch of recovery codes as acknowledged | Yes (`bw_session`) | Yes (`X-CSRF-Token`) |
| `POST` | `/recover` | Consumes single recovery code, updates password, revokes all sessions | No | No (Rate limited) |

---

## 4. Database Schema & Migration

### Alembic Migration
- File: [`backend/alembic/versions/6a1708d79bc1_create_identity_tables.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/alembic/versions/6a1708d79bc1_create_identity_tables.py)
- Applied to development database: `breathewise` on `127.0.0.1:5432`.

### Tables Created
1. `users`:
   - `id`: UUID (Primary Key)
   - `display_name`: VARCHAR(100)
   - `email`: VARCHAR(255)
   - `normalized_email`: VARCHAR(255) (Unique Index)
   - `password_hash`: VARCHAR(255) (Argon2id)
   - `email_verified_at`: TIMESTAMP WITH TIME ZONE (nullable)
   - `recovery_codes_acknowledged_at`: TIMESTAMP WITH TIME ZONE (nullable)
   - `created_at`, `updated_at`: TIMESTAMP WITH TIME ZONE
2. `sessions`:
   - `id`: UUID (Primary Key)
   - `user_id`: UUID (Foreign Key `users.id` ON DELETE CASCADE, Indexed)
   - `session_token_hash`: VARCHAR(64) (Unique Index, SHA-256)
   - `csrf_token`: VARCHAR(64) (nullable)
   - `ip_address`: VARCHAR(45) (nullable)
   - `user_agent`: VARCHAR(512) (nullable)
   - `created_at`, `last_activity_at`, `expires_at`: TIMESTAMP WITH TIME ZONE
   - `revoked_at`: TIMESTAMP WITH TIME ZONE (nullable)
3. `recovery_codes`:
   - `id`: UUID (Primary Key)
   - `user_id`: UUID (Foreign Key `users.id` ON DELETE CASCADE, Indexed)
   - `batch_id`: UUID (Indexed)
   - `code_hash`: VARCHAR(255) (Argon2id)
   - `created_at`: TIMESTAMP WITH TIME ZONE
   - `consumed_at`: TIMESTAMP WITH TIME ZONE (nullable)
   - `invalidated_at`: TIMESTAMP WITH TIME ZONE (nullable)

---

## 5. Security & Configuration Policies

### Password Policy
- **Development/Testing Minimum Length**: 8 characters (`PASSWORD_MIN_LENGTH=8` in `backend/app/core/config.py` and `frontend/src/shared/passwordPolicy.ts`).
- **Production Standard**: Minimum 15 characters.
- **Production Release Guard**: Built into `Settings.check_production_safety`. If `APP_ENV == "production"` and `PASSWORD_MIN_LENGTH < 15`, backend startup raises a `ValueError` immediately. Tested and verified in `test_production_safety_guard_enforcement`.

### Session Timeouts
- **Idle Timeout**: 48 hours (`SESSION_IDLE_TIMEOUT_SECONDS = 172800`). Session is revoked on access if inactive for > 48 hours.
- **Absolute Expiry**: 14 days (`SESSION_ABSOLUTE_TIMEOUT_SECONDS = 1209600`). Session is revoked regardless of activity after 14 days.

### Environment Variables
Configured in `.env` and `backend/.env`:
- `APP_ENV`: `development`
- `POSTGRES_DB`: `breathewise`
- `POSTGRES_USER`: `breathewise_user`
- `POSTGRES_PASSWORD`: `root1234`
- `POSTGRES_PORT`: `5432`
- `DATABASE_URL`: `postgresql+psycopg://breathewise_user:root1234@localhost:5432/breathewise`
- `FRONTEND_ORIGIN`: `http://localhost:5173`
- `PASSWORD_MIN_LENGTH`: `8`
- `SECRET_KEY`: (Secret string)

---

## 6. Verification Results

### Backend Automated Test Suite
Ran 14 pytest integration tests in `backend/tests/test_auth.py`:
- `test_password_policy_boundary`: **PASSED** (Rejects < 8 chars).
- `test_register_and_receive_recovery_codes`: **PASSED** (10 codes, `XXXX-XXXX-XXXX-XXXX` format, cookies set).
- `test_duplicate_normalized_email_rejection`: **PASSED** (409 Conflict with case/whitespace variations).
- `test_invalid_login_and_unknown_account_safety`: **PASSED** (Constant-time 401).
- `test_login_me_logout_flow`: **PASSED** (Register -> /me -> Logout -> /me 401 -> Login -> /me 200).
- `test_csrf_validation_on_mutating_requests`: **PASSED** (Rejects missing/invalid `X-CSRF-Token`, accepts matching).
- `test_password_change_and_session_invalidation`: **PASSED** (Requires current password, revokes other sessions).
- `test_recovery_code_single_use_and_session_revocation`: **PASSED** (Single-use consumption, revokes all sessions, prevents reuse).
- `test_recovery_code_regeneration_invalidates_old_codes`: **PASSED** (Old codes invalidated, new codes work).
- `test_idle_and_absolute_session_expiry`: **PASSED** (Independent idle timeout enforcement).
- `test_rate_limiting`: **PASSED** (429 Too Many Requests after threshold).
- `test_production_safety_guard_enforcement`: **PASSED** (Production startup guard verified).
- `test_logout_all_sessions`: **PASSED** (Revokes all active user sessions).
- `test_untrusted_origin_csrf_rejection`: **PASSED** (Cross-origin mutating requests rejected).

### Backend Linter & Formatter
- `ruff check .`: **0 errors**.
- `ruff format --check .`: **All files formatted**.

### Real PostgreSQL Integration Verification
- Direct execution script against running `breathewise` database on port 5432:
  - Created test adult user with Argon2id hash.
  - Generated 10 recovery codes and persisted hashes.
  - Authenticated and retrieved session.
  - Successfully cleaned up test record.

### Frontend Type Check & Linter
- `npm run build`: `tsc -b && vite build` completed cleanly (0 errors).
- `npm run lint`: `oxlint src` found **0 warnings and 0 errors** on 19 files.

---

## 7. Remaining Work for Phase 1C

In Phase 1C, the household management subsystem will be implemented:
1. Household entity persistence in database (`households`, `memberships`, `invitations`).
2. Creating a household makes the adult user a Household Administrator.
3. Joining a household via invitation token.
4. Populating live dashboard routes (`/household/admin` and `/household/member`) from real household database records rather than redirecting to onboarding.
