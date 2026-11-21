# Phase 1A.5 Handoff: Adult Member Dashboard UI

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1A.5 (Follows Phase 1A.4)  
**Completed**: 22 November 2026  
**Status**: Foundation UI Slices (1A.1–1A.5) Implemented — Ready for Phase 1B (Backend Authentication & Persistence)

---

## 1. Summary of Changes

1. **Shared Application Shell (`HouseholdShell.tsx`)**:
   - Extracted shared workspace navigation, header bar with household context (`Sharma Residence`), account menu, skip-to-content accessibility link, and responsive layouts into a reusable [`HouseholdShell.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/HouseholdShell.tsx).
   - Refactored both `AdminDashboardPage.tsx` and `MemberDashboardPage.tsx` to reuse this shell without duplicating layout code or coupling ordinary members to administrative data.

2. **Adult Member Dashboard UI (`MemberDashboardPage.tsx`)**:
   - Accessible directly at `/household/member` (and via `/dashboard` resolver).
   - **Page Header**: Displays page title *“Your household”* and supporting text *“Welcome to Sharma Residence. Coordinate schedules, journeys, and air actions as an adult member.”*
   - **Workspace & Privacy Introduction**:
     - Welcomes the member and clearly articulates privacy boundaries: *"Household administrators manage membership invitations and household settings. They cannot view your private calendar titles, personal destinations, or account passwords."*
   - **Permitted Member Directory**:
     - Lists household members with avatar initials and role badges (*Administrator* / *Member*), identifying the current adult with a *"You"* badge.
     - Explains: *"Only display names and active household roles are shared in the member directory. Private email addresses remain strictly confidential."*
   - **Upcoming Capabilities (Secondary & Informational)**:
     - Clear introductory cards for *Family Day Planner*, *Sustainable Journeys*, and *Home Air Action Plan* (no fake charts, metrics, or dead links).
   - **Exclusion of Administrative Controls**:
     - Ordinary members do **not** receive setup checklists, invitation generation/revocation buttons, member management controls, or household settings.

3. **Routing & Context Resolution**:
   - Updated [`App.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/app/App.tsx):
     - `/household/admin` resolves to `AdminDashboardPage`.
     - `/household/member` resolves to `MemberDashboardPage`.
     - `/dashboard` resolves to `MemberDashboardPage` in development.
     - Preserves full browser history navigation (`pushState` and `popstate`).

---

## 2. Status of Phase 1A Slices (1A.1 – 1A.5)

- **1A.1 (Login UI)**: Complete. Clean two-column layout, password visibility toggle, accessible error focus, and prefill integration.
- **1A.2 (Registration & Recovery UI)**: Complete. Adult registration with managed child profile notice, single-use recovery code issuance presentation component, account recovery screen, and navigation linking.
- **1A.3 (Household Onboarding UI)**: Complete. Onboarding choice cards, create household with IANA timezone detection, and join household with code review.
- **1A.4 (Household Administrator Dashboard UI)**: Complete. Setup checklist, member directory, pending invitations, and invite adult dialog.
- **1A.5 (Adult Member Dashboard UI)**: Complete. Focused member workspace, shared shell, permitted member directory, and privacy boundary explanations.

> **Important Integration Notice**: Phases 1A.1 through 1A.5 deliver the **frontend user interface and client-side behavior**. Real backend authentication, database models, migrations, session cookies, and persistent authorization remain deferred to **Phase 1B** and **Phase 1C**.

---

## 3. Temporary Password Policy Notice

- **Current Setting**: Minimum 8 characters (`minLength: 8`, `maxLength: 128`), allowing spaces, numbers, and symbols.
- **Location**: Defined centrally in [`frontend/src/shared/passwordPolicy.ts`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/shared/passwordPolicy.ts).
- **Release Reminder**: This 8-character setting was adjusted for user testing convenience in Phase 1A.3 and remains in place. It must be formally reviewed and aligned with the backend specification prior to production release.

---

## 4. Files Created and Changed

- **Created**:
  - `frontend/src/features/household/HouseholdShell.tsx`
  - `frontend/src/features/household/MemberDashboardPage.tsx`
  - `frontend/src/shared/formatters.ts` (shared `getInitials` helper)
  - `docs/iteration-1/phase-1a.5-handoff.md`
- **Updated**:
  - `frontend/src/features/household/AdminDashboardPage.tsx` (Refactored to use `HouseholdShell`)
  - `frontend/src/app/App.tsx` (Integrated `/household/member` and `/dashboard` resolver)

---

## 5. Verification Results

1. **TypeScript Type Checking & Production Build**:
   ```bash
   cd frontend && npm run build
   ```
   *Result*: **Passed**. Built 35 modules into production bundle with **0 type errors**.
2. **Linting**:
   ```bash
   cd frontend && npm run lint
   ```
   *Result*: **Passed**. `oxlint src` inspected 17 files with **0 errors and 0 warnings**.
3. **Infrastructure Isolation**:
   - BreatheWise database configuration (`breathewise` with `breathewise_user`) and Docker Compose services remain intact. Unrelated projects and containers were untouched.

---

## 6. Manual Visual Checks for the User

Start the frontend development server:
```bash
cd frontend
npm run dev
```

1. **Adult Member Dashboard** ([http://localhost:5173/household/member](http://localhost:5173/household/member)):
   - **Header & Workspace**:
     - Verify the title reads *"Your household"* with supporting text *"Welcome to Sharma Residence. Coordinate schedules, journeys, and air actions as an adult member."*
     - Verify the account menu in the top right shows Rajesh Sharma ("RS") with role "Adult Member".
   - **Absence of Administrator Controls**:
     - Confirm there is **no setup checklist**.
     - Confirm there is **no pending invitations list**.
     - Confirm there is **no "Invite adult" button**.
   - **Member Directory**:
     - Check the member directory showing Priya Sharma (Administrator) and Rajesh Sharma (Member, with the *"You"* badge).
     - Confirm no private email addresses, passwords, or personal calendars are displayed.
   - **Privacy Notice**:
     - Read the privacy callout explaining that administrators cannot view private appointment titles, locations, or account credentials.
   - **Account Menu Sign Out**:
     - Open the account menu and click *"Sign out"*: verify it returns to `/login`.

2. **Administrator Dashboard Check** ([http://localhost:5173/household/admin](http://localhost:5173/household/admin)):
   - Verify that the administrator dashboard still displays the setup checklist, pending invitations, and *"Invite adult"* action for Priya Sharma.
