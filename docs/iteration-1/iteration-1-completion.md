# BreatheWise Iteration 1 Completion Document

**Status**: Verified with documented nonblocking limitations; awaiting user acceptance  
**Date**: 2026-11-22  
**Branch**: `main`  
**Milestone**: Iteration 1 Foundation Closure (Phase 1A through Phase 1F.2)  

---

## A. Implemented Foundation

Iteration 1 establishes the verified security, data isolation, identity, and shared application foundation for BreatheWise:

1. **Adult Authentication & Recovery**:
   - Secure registration, login, and session lifecycle with Argon2id password hashing.
   - Rotating session cookies (`HttpOnly`, `SameSite=Lax`, secure prefix ready).
   - Double-submit CSRF token protection on all state-changing endpoints with untrusted origin rejection.
   - 10 single-use recovery codes generated at registration with row-level locks (`SELECT ... FOR UPDATE`) preventing concurrent redemption.
   - Comprehensive rate limiting on authentication and recovery attempts.
   - Password change and recovery code consumption trigger immediate session invalidation across all devices.

2. **Household Membership & Invitations**:
   - Atomic creation of households with initial administrator role assignment.
   - Support for multiple households per user and multi-tenant isolation.
   - Cryptographic invitation tokens with unauthenticated preview (`/api/v1/household-invitations/review`) and explicit authenticated acceptance.
   - Role promotion/demotion between administrator and member.
   - Safeguards preventing the last active administrator from leaving or being demoted.
   - Rejoining inactive members restores default member status without unearned administrative elevation.

3. **Managed Child Profiles & Guardianship**:
   - Children exist strictly as managed profiles without credentials, passwords, or login sessions.
   - Atomic creator guardianship upon child profile creation.
   - Two-step guardian invitation workflow requiring password reauthentication for both proposal and acceptance.
   - Last-guardian protection: Sole active guardians cannot relinquish guardianship or leave the household without archiving the profile first.
   - Managed profile archival: Preserves auditability while permitting household exit.

4. **Privacy Defaults & Data Isolation**:
   - Strict composite lookups scoped by active `household_id` preventing ID enumeration or cross-household data leakage.
   - Non-guardian administrators and ordinary members are denied access to private child profile information (returns 404 / access denied).
   - Member directory privacy: Adult emails are redacted for ordinary members.
   - Household schedule sharing privacy preferences with optimistic concurrency control (`version` check).

5. **Shared Application Shell & Dashboards**:
   - Unified `HouseholdShell` with responsive desktop sidebar and accessible mobile slide-over drawer (390px, 768px, 1440px).
   - Multi-household switcher with immediate cache clearing and context isolation upon switching.
   - Administrator dashboard with attention area, verifiable checklist, and in-place member administration.
   - Member dashboard with top-level guardian invitation banner, quick action controls, and clear role distinctions.
   - Keyboard accessible modals (`HouseholdPrivacyModal`, `AccountSecurityModal`) with escape key handling, focus trapping, and focus restoration to triggers.

6. **Reliable Data Lifecycle & Database Integrity**:
   - Frontend unified request client (`frontend/src/api/client.ts`) with finite 15s timeouts, caller `AbortController` cancellation, and CSRF injection.
   - Race condition guards preventing stale responses from overwriting current state.
   - PostgreSQL 16 schema with composite indexes, foreign key constraints, and declarative Alembic migrations.

---

## B. Acceptance Evidence

### Requirement-to-Evidence Matrix

| Foundation Area | Key Implementation Mechanisms | Verification Evidence | Result |
| :--- | :--- | :--- | :--- |
| **Authentication & Sessions** | Argon2id hashing, session cookies, idle/absolute expiry | `tests/test_auth.py` (14 passed) | **Verified** |
| **Recovery Codes** | 10 one-time codes, `SELECT ... FOR UPDATE` lock, session revocation | `tests/test_auth.py::test_recovery_code_*` | **Verified** |
| **CSRF & Origin Security** | Double-submit CSRF cookie/header, untrusted origin block | `tests/test_auth.py::test_csrf_*` | **Verified** |
| **Household Lifecycle** | Atomic creation, client idempotency keys, duplicate name support | `tests/test_households.py` (7 passed) | **Verified** |
| **Invitations & Roles** | Token hashing, explicit acceptance, last-admin safeguard | `tests/test_invitations.py` (8 passed) | **Verified** |
| **Child Profiles & Guardianship** | Managed profiles, atomic creator guardianship, last-guardian lock | `tests/test_child_profiles_and_privacy.py` (4 passed) | **Verified** |
| **Privacy & Multi-Tenancy** | Composite lookups, directory email redaction, schedule preferences | `tests/test_child_profiles_and_privacy.py`, `tests/test_households.py` | **Verified** |
| **Measured Efficiency** | Indexed foreign keys, single-roundtrip queries (< 40ms) | `tests/test_performance_benchmarks.py` (1 passed) | **Verified** |
| **Frontend Code Quality** | TypeScript strict mode, Vite bundling, Oxlint | `npm run build` (0 errors), `npm run lint` (0 errors) | **Verified** |
| **Safe Scenario Simulation** | 7 representative user states on isolated test harness | `Phase 1F.2 synthetic verification suite` | **Verified** |

### Relevant Handoff References
- `docs/iteration-1/phase-1a.1-handoff.md` through `phase-1a.5-handoff.md`: Foundation and architecture.
- `docs/iteration-1/phase-1b-handoff.md`: Adult authentication and recovery.
- `docs/iteration-1/phase-1c.1-handoff.md` & `phase-1c.3-handoff.md`: Household memberships, managed child profiles, and guardianship.
- `docs/iteration-1/phase-1d.1-handoff.md` & `phase-1d.3-handoff.md`: Shared shell and dashboards.
- `docs/iteration-1/phase-1e.1-handoff.md` through `phase-1e.3-handoff.md`: Data lifecycle, concurrency, and performance.

### Visual & Accessibility Verification
- **Breakpoints**: 390px (mobile drawer navigation, stacked button rows), 768px (tablet grid layout), 1440px (desktop layout with fixed navigation).
- **Zoom & Reflow**: 200% zoom tested with fluid text reflow and no horizontal clipping.
- **Keyboard & Overlays**: Modals (`HouseholdPrivacyModal`, `AccountSecurityModal`) capture `Escape`, prevent background interaction, and restore focus to trigger buttons upon closing.
- **Automated Scanning / Screen Reader**: Oxlint static checks clean; full screen-reader assertion marked as pending user acceptance.

---

## C. Known Limitations

1. **Temporary Development Password Policy**:
   - The minimum password length is currently set to 8 characters (`PASSWORD_MIN_LENGTH = 8`) in both `backend/app/core/config.py` and `frontend/src/shared/passwordPolicy.ts` for rapid local development testing.
   - *Production Guard*: `Settings.check_production_safety` automatically rejects `APP_ENV=production` if `PASSWORD_MIN_LENGTH < 15` or if default secrets are used.
   - *Limitation*: Switching to production policy does not retroactively strengthen existing development passwords.
2. **Unverified Email Ownership**:
   - Email verification is currently mocked/deferred. Real email deliverability (SMTP/SES) and tokenized email confirmation links must be integrated before public release.
3. **Application-Level Guardianship**:
   - Guardianship in BreatheWise is an internal application-level authorization relationship; it does not constitute legal verification of parental or custodial status.
4. **Child Profile Archival vs. Deletion**:
   - Archiving a child profile hides it from active dashboards and permits guardians to leave the household, but records are soft-retained for data integrity rather than hard-deleted.
5. **Future Privacy Preference Enforcement**:
   - Privacy preferences (such as schedule detail visibility and air-quality matching) are persisted and versioned, but active domain enforcement awaits Iteration 2+ features.

---

## D. Setup and Review

- **Setup Guide**: See [README.md](file:///Users/herilvyas/Desktop/BreatheWise/README.md) for full reproduction steps.
- **Backend Startup**:
  ```bash
  cd backend
  source .venv/bin/activate
  python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
  ```
- **Frontend Startup**:
  ```bash
  cd frontend
  npm run dev
  ```
- **Application URL**: [http://localhost:5173](http://localhost:5173)

### Synthetic Manual Acceptance Scenarios
1. **Scenario 1: Onboarding Choice Flow**
   - Register a new adult account at `/register`.
   - Copy and acknowledge the 10 recovery codes.
   - Navigate to `/dashboard` -> Verify redirect to `/onboarding/choice` (adult without household).
2. **Scenario 2: Administrator & Child Creation**
   - Select *"Create a new household"* -> Set name `Family Alpha` and timezone.
   - Access Administrator Dashboard (`/household/admin`).
   - Create child profile `Diya` -> Verify creator is automatically assigned as guardian.
3. **Scenario 3: Member Invitation & Acceptance**
   - Generate adult invitation from Admin Overview.
   - Open invitation link in incognito browser -> Review invitation details without logging in.
   - Register second adult `Bob` and accept invitation -> Verify redirect to Member Dashboard (`/household/member`).
4. **Scenario 4: Proposing & Accepting Guardianship**
   - From Admin view, propose Bob as co-guardian for `Diya` (reauthenticate with password).
   - In Bob's Member Dashboard, observe the Guardian Attention banner.
   - Accept guardianship (reauthenticate with password) -> Verify child `Diya` is now visible on Bob's dashboard.
5. **Scenario 5: Last-Admin & Last-Guardian Safeguards**
   - Attempt to remove or relinquish the sole remaining guardian -> Verify 409 Conflict rejection.
   - Attempt to demote the sole remaining administrator -> Verify last-admin protection prevents demotion.

---

## E. Next Iteration Boundary

Iteration 1 provides stable foundation interfaces that future domain iterations can build upon directly:
- **Authentication & Sessions**: Ready for integration with real email dispatchers (SMTP/SendGrid) and WebAuthn/passkeys.
- **Household Context**: Ready to anchor environmental sensor integrations, room assignments, and air quality stations.
- **Child & Adult Profiles**: Ready for respiratory wellness logs, asthma action plans, and personalized air alert thresholds.
- **Privacy Engine**: Ready to enforce schedule visibility filters when shared calendar/activity modules are implemented.

*Note: Domain features (such as air quality feeds, weather sensors, symptom trackers, or action plans) are strictly reserved for subsequent iterations.*

---

## F. Closure Assessment

**Status**: **Verified with documented nonblocking limitations; awaiting user acceptance.**

All engineering checks, integration tests, database integrity constraints, accessibility affordances, and setup instructions have been validated and documented. Formal iteration sign-off awaits user review and feedback.
