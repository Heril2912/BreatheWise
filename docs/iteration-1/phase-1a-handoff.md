# Phase 1A Handoff: Experience, Privacy, and API Contracts

> **SUPERSEDED / REFERENCE ONLY**  
> **Status**: Superseded by Phase 1A.1. The previously demonstrated preview workbench, simulation controls, and demo shell were rejected and removed. Active implementation proceeds incrementally via Phase 1A.1 (Login UI).

---

## 1. What Was Created
1. **Design & Contract Specification** (`docs/iteration-1/phase-1a-foundation.md`):
   - Detailed user flows: Adult account registration, recovery code presentation, household creation/joining, existing login, single-use recovery code account reset, child profile creation by designated guardians, and membership revocation.
   - Comprehensive Actor-by-Resource Privacy and Authorization Matrix covering Administrators, Ordinary Members, Designated Guardians, External Users, and Anonymous Visitors.
   - Rigorous data contracts for `User`, `Session`, `RecoveryCode`, `Household`, `Membership`, `HouseholdInvitation`, `ChildProfile`, `GuardianRelationship`, and `PrivacyPreference`.
   - Complete `/api/v1` operation contracts with explicit request/response schemas, error envelope, and concurrency semantics.
   - Security specifications for server-managed sessions (HttpOnly cookies, Argon2id password hashing, CSRF headers, rate limiting, and atomic single-use recovery code consumption).
2. **Design Tokens & Visual Foundation**:
   - `frontend/src/styles/tokens.css`: Warm neutral palette, deep green brand accents, status colors, typography scale, spacing units, shadows, radii, and `prefers-reduced-motion` compliance.
   - `frontend/src/styles/components.css`: Global styles for cards, form controls, notices, badges, empty states, and loading skeleton pulse animations.
3. **Accessible UI Component Primitives**:
   - `Button.tsx`: Primary, secondary, ghost, and destructive variants with loading and disabled states.
   - `Input.tsx`: Accessible labeled input with helper text, error announcement (`role="alert"`), and show/hide password toggle.
   - `Notice.tsx`: Semantic status banners (info, warning, error, success).
   - `Card.tsx`: Standard surface and subtle variant.
   - `Skeleton.tsx`: Text, title, and box shimmer placeholders.
   - `EmptyState.tsx`: Structured empty screen layout with title, description, and primary call-to-action.
4. **Interactive Development Preview Environment**:
   - `frontend/src/preview/LoginPreview.tsx`: Form with email/password, show/hide toggle, and visual state simulators (Normal, Submitting, Invalid Credentials).
   - `frontend/src/preview/RegisterRecoveryPreview.tsx`: Multi-step flow showcasing account registration, 10 synthetic recovery codes in an accessible grid with copy/download simulations and acknowledgment gate, and account recovery flow.
   - `frontend/src/preview/HouseholdOnboardingPreview.tsx`: Create Household, Join via Invitation Token, No-Household empty state, and Expired Invitation notice.
   - `frontend/src/preview/DashboardPreview.tsx`: Responsive dashboard layout with sidebar navigation, active household display name, setup progress meter, permitted members roster, pending invitations, quick action triggers, introductory cards for F01/F02/F06, loading skeleton, empty household, and resilient provider outage state.
   - `frontend/src/preview/PreviewShell.tsx`: Unified preview shell with persistent demo disclaimer, screen switcher tabs, and live backend connectivity inspector.

---

## 2. Files Created and Changed

- **Documentation**:
  - `docs/iteration-1/phase-1a-foundation.md` (Created)
  - `docs/iteration-1/phase-1a-handoff.md` (Created)
- **Frontend Styles & Components**:
  - `frontend/src/styles/tokens.css` (Created)
  - `frontend/src/styles/components.css` (Created)
  - `frontend/src/styles/main.css` (Updated)
  - `frontend/src/components/Button.tsx` (Created)
  - `frontend/src/components/Input.tsx` (Created)
  - `frontend/src/components/Notice.tsx` (Created)
  - `frontend/src/components/Card.tsx` (Created)
  - `frontend/src/components/Skeleton.tsx` (Created)
  - `frontend/src/components/EmptyState.tsx` (Created)
- **Frontend Preview**:
  - `frontend/src/preview/LoginPreview.tsx` (Created)
  - `frontend/src/preview/RegisterRecoveryPreview.tsx` (Created)
  - `frontend/src/preview/HouseholdOnboardingPreview.tsx` (Created)
  - `frontend/src/preview/DashboardPreview.tsx` (Created)
  - `frontend/src/preview/PreviewShell.tsx` (Created)
  - `frontend/src/app/App.tsx` (Updated to render preview shell)

---

## 3. Decisions Recorded
1. **Explicit Guardianship vs Administration**:
   - Household Administrators do *not* automatically become guardians of children in the household. Guardianship is an explicit `GuardianRelationship` record. Non-guardian members see only child display names and assigned schedules.
2. **Separation of Visibility & Matching Consent**:
   - Consenting to schedule matching for shared journeys does not reveal private calendar appointment titles, purposes, or locations. Private commitments block time windows as "Unavailable" without leaking details.
3. **Recovery Code Architecture**:
   - Initial recovery relies on 10 single-use high-entropy recovery codes. Only Argon2id hashes are stored. Account recovery automatically revokes all existing sessions across devices.
4. **Data Minimization for Children**:
   - Managed child profiles strictly avoid collecting exact date of birth, school names, medical data, or live location tracking.
5. **No Local Container/Stack Disruptions**:
   - Docker Compose configuration for PostgreSQL 16 Alpine and native frontend/backend execution conventions remain intact.

---

## 4. How to Open the Visual Preview
In a terminal from `frontend/`:
```bash
cd frontend
npm run dev
```
Open your browser to:
**`http://localhost:5173`**

Use the navigation tabs at the top of the preview to switch between:
- 📊 **Dashboard** (Household Hub, setup progress, member roster, feature cards)
- 🔑 **Login** (Credential submission, show/hide password, error states)
- 📝 **Register & Recovery** (Account creation, recovery code issuance, account recovery)
- 🏡 **Household Onboarding** (Household creation, invitation acceptance, empty & expired states)
- 🩺 **Live API Status** (Verifies connectivity with the running FastAPI backend)

---

## 5. Checks Run and Observed Results

1. **Frontend TypeScript Type Checking & Production Build**:
   ```bash
   cd frontend && npm run build
   ```
   *Result*: **Passed**. `tsc -b && vite build` built cleanly with zero type errors (1 chunk: 254.53 kB / gzip: 75.96 kB).
2. **Frontend Linting**:
   ```bash
   cd frontend && npm run lint
   ```
   *Result*: **Passed**. `oxlint src` inspected 13 files with 116 rules and reported **0 warnings and 0 errors**.
3. **Accessibility & Responsive Semantics**:
   - Visible focus states defined for all interactive controls (`:focus-visible`).
   - Accessible show/hide password toggle labels.
   - Accessible error text association (`role="alert"` and `aria-describedby`).
   - `prefers-reduced-motion` media queries applied.
4. **Backend Non-Regressive State**:
   - Backend requirements and virtual environment left intact; no backend business logic modified.

---

## 6. Known Limitations
- The preview runs client-side with synthetic fixtures. Form submissions in the preview demonstrate visual states (e.g. submitting, error, and success notices) without writing to PostgreSQL or sending network mutations.
- Real authentication, session cookie issuance, password hashing, and database migrations will be implemented in Phase 1B and 1C.

---

## 7. Unresolved Product Decisions & Recommended Defaults
1. **Multiple Household Memberships**:
   - *Question*: Can an adult belong to multiple households simultaneously in Release 1?
   - *Recommended Default*: The data model and contracts support multiple memberships via an explicit `household_id` parameter on requests. However, for Phase 1 UI simplicity, the application will default to the user's primary/first household and provide a dropdown switcher if more than one exists.
2. **Invitation Expiry Window**:
   - *Question*: How long should household invitation tokens remain valid?
   - *Recommended Default*: 7 days. Administrators can revoke active invitations at any time before acceptance.

---

## 8. Dependencies for Phase 1B
- Phase 1B will implement:
  - SQLAlchemy ORM models corresponding to `User`, `Session`, and `RecoveryCode`.
  - Alembic migration for initial identity schema.
  - Argon2id password hashing and session rotation.
  - Live `/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me`, and `/api/v1/auth/recover` endpoints.
