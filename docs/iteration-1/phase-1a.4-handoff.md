# Phase 1A.4 Handoff: Household Administrator Dashboard UI

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1A.4 (Follows Phase 1A.3)  
**Completed**: 22 November 2026  
**Status**: Complete — Ready for Phase 1A.5 (Adult Member Dashboard)

---

## 1. What Changed

1. **Automatic Redirect with Prefilled Email from Registration to Login**:
   - In `RegisterPage.tsx`, upon successful creation of an account (valid display name, email, and password), the page automatically transitions to `/login` with the registered email.
   - In `LoginPage.tsx`, the `initialEmail` prop immediately prefills the email field so the user does not need to retype their email address.
   - In `App.tsx`, URL query parameter persistence (`/login?email=...`) ensures that page refreshes on the login screen retain the prefilled email.

2. **Household Administrator Dashboard UI** ([`AdminDashboardPage.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/AdminDashboardPage.tsx) & [`AdminDashboardPage.css`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/AdminDashboardPage.css)):
   - Accessible at `/household/admin`.
   - **Header & Household Context**:
     - Top bar displaying the managed household name (*"Sharma Residence"*) and a badge.
     - Administrator account menu showing avatar initials ("PS"), user display name, and a sign-out action (returns to `/login`).
     - Accessible dropdown with outside click and `Escape` key listeners.
   - **Setup Checklist**:
     - Compact checklist reflecting current household status:
       - ✓ Household established
       - ✓ Time zone configured (`Asia/Kolkata`)
       - ✓ Adult member joined (or a clear prompt to invite an adult member if only one adult belongs).
   - **Permitted Member Directory**:
     - Lists household members showing display name, avatar initials, role badge (*Administrator* / *Member*), and a *"You"* marker for the current administrator.
     - Explains: *"Each adult controls their private profile and credentials. Administrators manage household access only."*
     - No private email addresses, passwords, or personal schedules are exposed.
   - **Pending Invitations**:
     - Summary of active invitations showing label, expiration timeframe, and status badge (*"Pending acceptance"*). Full token secrets are never exposed in list views.
   - **Upcoming Capabilities (Secondary & Informational)**:
     - Clear cards introducing *Family Day Planner*, *Sustainable Journeys*, and *Home Air Action Plan* with calm introductory descriptions (no fake activity, charts, or dead links).
   - **Invite Adult Action**:
     - Clicking *"Invite adult"* opens an accessible modal dialog honestly explaining: *"Invitation generation and delivery will be available when member invitation services are connected in Phase 1B/1C."* Focus and Escape behaviors are fully supported.
   - **Skip to Content Link**:
     - An accessible `.skip-link` allows keyboard users to jump directly to the `#admin-main-content` area.

---

## 2. Password Policy Testing Configuration Note

- **Current Setting**: Minimum 8 characters (`minLength: 8`, `maxLength: 128`), allowing spaces, numbers, and symbols.
- **Location**: Defined centrally in [`frontend/src/shared/passwordPolicy.ts`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/shared/passwordPolicy.ts).
- **Review Notice**: This 8-character setting was adjusted for user testing convenience in Phase 1A.3 and is retained unchanged in this task. It must be formally reviewed and aligned with the backend specification prior to production release.

---

## 3. Files Created and Changed

- **Created**:
  - `frontend/src/features/household/AdminDashboardPage.tsx`
  - `frontend/src/features/household/AdminDashboardPage.css`
  - `docs/iteration-1/phase-1a.4-handoff.md`
- **Updated**:
  - `frontend/src/features/login/LoginPage.tsx` (Supports prefilled `initialEmail`)
  - `frontend/src/features/auth/RegisterPage.tsx` (Redirects to `/login` with prefilled email on successful creation)
  - `frontend/src/app/App.tsx` (Wired `/household/admin` route, email prefill coordination, and URL query handling)

---

## 4. Live API Integration vs Fixture-Only Behavior

- **Frontend-only subphase**: No real backend session resolution or live dashboard endpoints were created.
- The dashboard is built against a typed view model (`HouseholdAdminViewModel`).
- When accessed in development mode (`import.meta.env.DEV`), a subtle banner informs the reviewer: *"Development inspection: Viewing the household administrator dashboard with synthetic fixture data. Excluded from production builds."*
- Unauthenticated visitors are not permitted into real user accounts in production.

---

## 5. Checks Performed and Observed Results

1. **TypeScript Type Checking & Production Build**:
   ```bash
   cd frontend && npm run build
   ```
   *Result*: **Passed**. Built 32 modules into production bundle with **0 type errors**.
2. **Linting**:
   ```bash
   cd frontend && npm run lint
   ```
   *Result*: **Passed**. `oxlint src` passed across all 14 files with **0 warnings and 0 errors**.
3. **Git Hygiene & Clean Status**:
   - Backend `.venv`, Compose configuration, and database credentials remain intact.

---

## 6. Manual Visual Checks for the User

Start the frontend development server:
```bash
cd frontend
npm run dev
```

1. **Registration-to-Login Prefill Flow**:
   - Open [http://localhost:5173/register](http://localhost:5173/register).
   - Enter display name `test`, email `test@1.com`, and an 8+ character password in both fields (e.g. `password123`).
   - Click **Create account**.
   - **Verify**: The browser immediately navigates to `/login?email=test%401.com` and the Email address input is automatically filled with `test@1.com`.

2. **Household Administrator Dashboard**:
   - Open [http://localhost:5173/household/admin](http://localhost:5173/household/admin).
   - **Header & Account Menu**:
     - Verify household name *"Sharma Residence"* in the top bar.
     - Click the account menu trigger (avatar "PS" / Priya Sharma): verify the dropdown appears; click *"Sign out"* to verify navigation to `/login`. Press `Escape` to verify the menu closes.
   - **Setup Checklist**:
     - Check the completed items: Household established, Time zone configured, and Adult member joined.
   - **Member Directory**:
     - Verify the member list showing Priya Sharma (with *"You"* and *"Administrator"* badges) and Rajesh Sharma (*"Member"* badge).
     - Verify that no private emails or passwords are shown.
   - **Pending Invitations**:
     - Check the pending invitation card showing expiration without secret tokens.
   - **Invite Adult Action**:
     - Click *"Invite adult"*: check the modal dialog explaining backend connection in Phase 1B/1C; click *"Close"* or press `Escape` to dismiss.
   - **Responsive Layout**:
     - Test at 1440px desktop (two-column with dark green sidebar) and 390px mobile (compact top nav, single-column content, no horizontal scrolling).
