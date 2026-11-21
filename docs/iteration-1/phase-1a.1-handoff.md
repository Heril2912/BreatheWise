# Phase 1A.1 Handoff: Dedicated Login Page

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1A.1 (Supersedes rejected Phase 1A preview implementation)  
**Completed**: 21 November 2026  
**Status**: Complete — Ready for Phase 1A.2 (Registration & Recovery UI)

---

## 1. What Changed

1. **Complete Removal of Rejected Preview Implementation**:
   - Removed all preview screens (`LoginPreview.tsx`, `RegisterRecoveryPreview.tsx`, `HouseholdOnboardingPreview.tsx`, `DashboardPreview.tsx`).
   - Removed `PreviewShell.tsx` and all development artifacts: phase badges, preview pills, screen-switching development tabs, API/database connectivity badges in headers, state simulation buttons, synthetic household records, technical footer text, and F01/F02/F06 badges.
   - Removed dead preview components (`Card.tsx`, `EmptyState.tsx`, `Notice.tsx`, `Skeleton.tsx`, `Button.tsx`, `Input.tsx`, and `components.css`).
   - Replaced generic tokens with a focused, refined palette in `tokens.css` (deep forest greens `#163329` / `#1f4538` and warm neutrals `#faf8f5` / `#ffffff`).

2. **Creation of One Polished, Finished Login Page**:
   - Created `frontend/src/features/login/LoginPage.tsx` and `LoginPage.css`.
   - Wired `frontend/src/app/App.tsx` so that root `/` and `/login` resolve directly to this dedicated login view.
   - **Desktop Layout**: Full-height, balanced two-column composition (~45% brand editorial panel, ~55% warm off-white form area).
   - **Brand Panel**: Restrained BreatheWise wordmark and custom leaf/airway SVG logo mark, headline (*“A little planning. A better everyday.”*), supporting copy (*“Bring your household’s plans, journeys, and home-air actions together.”*), and subtle SVG background airflow artwork.
   - **Form Area**: Comfortable 420px max-width container, clean hierarchy with “Welcome back” heading, labeled inputs for email and password, accessible show/hide password toggle, “Forgot password?” action, full-width primary “Sign in” button, and secondary “Create an account” action.
   - **Mobile Layout**: Responsive single-column flow with a compact brand header, normal vertical scrolling, no fixed-height clipping, and no horizontal overflow.

3. **Honest Login Validation & Interactions**:
   - Both inputs start initially empty.
   - Required-field validation and email-format check.
   - Error messages announced via `role="alert"` and associated with input fields via `aria-describedby` and `aria-invalid`.
   - Focus is shifted to the first invalid field upon validation failure.
   - Preserves entered email address; does not trim or modify passwords.
   - Submitting valid credentials displays honest inline status: *“Sign-in will be available after account setup is connected.”* (no mock authorization, no fake redirects, no artificial delay).
   - Clicking “Forgot password?” or “Create an account” displays an inline notice that the relevant flow is coming in Phase 1A.2 (no dead `#` anchor tags).

4. **Documentation Status Correction**:
   - Marked `docs/iteration-1/phase-1a-foundation.md` and `docs/iteration-1/phase-1a-handoff.md` as **SUPERSEDED / REFERENCE ONLY**.
   - Recorded the revised delivery sequence:
     - **1A.1**: Login UI (Current)
     - **1A.2**: Registration and Recovery UI
     - **1A.3**: Household Onboarding
     - **1A.4**: Household Administrator Dashboard
     - **1A.5**: Adult Member Dashboard

---

## 2. Files Created and Changed

- **Removed**:
  - `frontend/src/preview/*`
  - `frontend/src/components/*`
  - `frontend/src/styles/components.css`
  - Root `package-lock.json` (cleaned up accidental root artifact)
- **Created**:
  - `frontend/src/features/login/LoginPage.tsx`
  - `frontend/src/features/login/LoginPage.css`
  - `docs/iteration-1/phase-1a.1-handoff.md`
- **Updated**:
  - `frontend/src/app/App.tsx`
  - `frontend/src/styles/tokens.css`
  - `frontend/src/styles/main.css`
  - `docs/iteration-1/phase-1a-foundation.md` (marked superseded)
  - `docs/iteration-1/phase-1a-handoff.md` (marked superseded)

---

## 3. Checks Run and Observed Results

1. **TypeScript Compilation & Production Build**:
   ```bash
   cd frontend && npm run build
   ```
   *Result*: **Passed**. Built 18 modules into production bundle with 0 errors (`dist/assets/index-7lZbfqzw.css` 6.71 kB, `dist/assets/index-VqltZJSV.js` 224.93 kB).
2. **Linting**:
   ```bash
   cd frontend && npm run lint
   ```
   *Result*: **Passed**. `oxlint src` reported **0 errors and 0 warnings** across all files.
3. **Backend Non-Interference**:
   - Backend `.venv`, PostgreSQL configuration, Compose file, and health endpoints were left completely untouched.

---

## 4. Authentication Limitations
- Real authentication is not connected in this subphase.
- When valid credentials are submitted, the page honestly displays: *“Sign-in will be available after account setup is connected.”*
- No hardcoded logins, mock users, or fake redirection were implemented.

---

## 5. Manual Visual Checks for the User

1. **Desktop View (e.g. 1440px wide)**:
   - Check the balanced two-column layout: deep forest green left panel (~45%) with white wordmark, custom SVG icon, headline, and airflow illustration; warm neutral right panel (~55%) with the 420px login form.
2. **Mobile View (e.g. 390px wide)**:
   - Check the single-column stacked layout; verify there is no horizontal scrollbar and that the form allows natural vertical scrolling.
3. **Validation & Interaction**:
   - Leave fields blank and press Enter or click "Sign in": Notice field errors appear and focus shifts to the email input.
   - Enter an invalid email (e.g. `user@test`): Notice the email format validation error.
   - Enter a valid email and password: Click "Show" / "Hide" to toggle password visibility.
   - Click "Sign in": Observe the honest inline status notice without any page reload or fake dashboard transition.
   - Click "Forgot password?" or "Create an account": Observe the inline notice explaining Phase 1A.2 availability.
