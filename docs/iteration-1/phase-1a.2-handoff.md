# Phase 1A.2 Handoff: Adult Registration, Recovery Codes, and Account Recovery UI

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1A.2 (Follows Phase 1A.1 Login UI)  
**Completed**: 21 November 2026  
**Status**: Ready for Phase 1A.3 (Household Onboarding)

---

## 1. Summary of Screens and Components Created

1. **Adult Registration Screen** (`/register`):
   - Created in [`frontend/src/features/auth/RegisterPage.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/auth/RegisterPage.tsx).
   - Follows the Phase 1A.1 two-column brand panel and warm neutral form design language.
   - Collects only display name, account email, password, and confirmation password.
   - Prominently informs the user that accounts are strictly for adult members and children are added later as managed dependent profiles.
   - Enforces display name non-empty/non-whitespace validation, email format checking, new password policy (minimum 15 characters, maximum 128 characters), and confirmation password matching.
   - Includes accessible show/hide password visibility toggles on both password fields.
   - Focuses the first invalid field upon submission error and associates error messages via `aria-describedby` and `role="alert"`.
   - Never trims, lowercases, or modifies passwords.
   - Displays honest status: *"Account creation will be available when registration is connected."*

2. **Account Recovery Screen** (`/recover`):
   - Created in [`frontend/src/features/auth/RecoverPage.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/auth/RecoverPage.tsx).
   - Collects account email, one unused single-use recovery code, new password, and confirmation password.
   - Clarifies that resetting a password revokes all active sessions across all devices.
   - Provides clear guidance for users without recovery codes: *"If you have lost your password and all recovery codes, self-service recovery is unavailable at this stage. Household administrators cannot reset adult passwords or bypass recovery."*
   - Enforces new password policy and confirmation matching with show/hide password controls.
   - Displays honest status: *"Password recovery will be available when account recovery is connected."*

3. **Reusable Recovery-Code Presentation Component**:
   - Created in [`frontend/src/features/auth/RecoveryCodeCard.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/auth/RecoveryCodeCard.tsx) and [`RecoveryCodeCard.css`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/auth/RecoveryCodeCard.css).
   - Presents recovery codes in an accessible, responsive monospace grid.
   - Features **"Copy all codes"** (with fallback clipboard mechanism and clear failure/success feedback) and **"Download as text file"** (creates clean plain-text file without email/identifiers and revokes object URLs immediately after download).
   - Gated by an explicit acknowledgment checkbox (*"I have saved my recovery codes."*); the Continue button is disabled until acknowledged.
   - Never logs, persists in `localStorage`/`sessionStorage`, or stores codes in the browser.

4. **Development-Only Recovery Code Fixture Route** (`/dev-recovery-codes`):
   - Created in [`frontend/src/features/auth/DevRecoveryFixturePage.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/auth/DevRecoveryFixturePage.tsx).
   - Only accessible in development mode (`import.meta.env.DEV`).
   - Uses synthetic sample codes clearly labelled as development fixtures for inspecting presentation, copy, and download behaviors without simulating fake account creation in production.

5. **Integrated Client-Side Navigation** ([`frontend/src/app/App.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/app/App.tsx)):
   - Connected `/login`, `/register`, and `/recover` via browser history API with full back/forward button support and direct address bar navigation/refresh.
   - Updated the Login page:
     - *"Create an account"* navigates to `/register`.
     - *"Forgot password?"* navigates to `/recover`.
   - Updated the Registration and Recovery pages:
     - Secondary actions navigate back to `/login`.

---

## 2. Proposed Password Policy (Recorded for Backend Alignment)

Defined in [`frontend/src/shared/passwordPolicy.ts`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/shared/passwordPolicy.ts):
- **Minimum length**: 15 characters.
- **Maximum length**: 128 characters (supports at least 64).
- **Character types**: Allows spaces, numbers, symbols, and all Unicode characters without arbitrary mandatory uppercase/special character composition rules.
- **Login immunity**: The minimum password length rule is **not** applied on the login form (login only enforces non-empty).

---

## 3. Recovery-Code Integration & Interruption Requirements

When the real backend authentication endpoints are connected in Phase 1B:
1. **Single-Use Verification**: Recovery codes are generated server-side using secure entropy and returned once upon registration.
2. **Hash-Only Storage**: The server stores only Argon2id hashes of the codes.
3. **Atomic Consumption**: Verifying a recovery code consumes it atomically inside a database transaction (`used_at = now()`).
4. **Session Revocation**: A successful recovery revokes all active sessions for that user account across all devices.
5. **No Client-Side Code Persistence**: Recovery codes must never be placed in `localStorage`, session storage, or URLs.
6. **Interruption Handling**: If a user refreshes or closes the browser before acknowledging recovery codes during registration, the backend must require a re-acknowledgment or recovery code regeneration flow before granting full household access.

---

## 4. Checks Performed and Observed Results

1. **TypeScript Type Checking & Production Build**:
   ```bash
   cd frontend && npm run build
   ```
   *Result*: **Passed**. 24 modules transformed, built into `dist/` with 0 type errors.
2. **Linting**:
   ```bash
   cd frontend && npm run lint
   ```
   *Result*: **Passed**. `oxlint src` completed on all 8 files with **0 warnings and 0 errors**.
3. **Git Hygiene & Clean Status**:
   - Backend `.venv`, PostgreSQL Compose configuration, and database files were preserved untouched.

---

## 5. Manual Visual Checks for the User

Start the frontend development server:
```bash
cd frontend
npm run dev
```

Visit the following URLs in your browser:

1. **Login Page**: [http://localhost:5173/login](http://localhost:5173/login) (or [http://localhost:5173/](http://localhost:5173/))
   - Click *"Create an account"*: Verifies instant navigation to `/register`.
   - Click *"Forgot password?"*: Verifies instant navigation to `/recover`.
   - Verify browser Back button returns to `/login`.

2. **Adult Registration Page**: [http://localhost:5173/register](http://localhost:5173/register)
   - Verify the brand panel and heading *"Create your account"*.
   - Leave fields blank and submit: Check that field error messages appear and focus moves to the display name field.
   - Enter a display name, enter an invalid email, and enter a password shorter than 15 characters: Verify the password length policy error (*"Password must be at least 15 characters long."*).
   - Enter mismatched passwords: Check the *"Passwords do not match."* error.
   - Toggle the show/hide password buttons on both password fields.
   - Enter valid details and submit: Verify the honest notice appears: *"Account creation will be available when registration is connected."*

3. **Account Recovery Page**: [http://localhost:5173/recover](http://localhost:5173/recover)
   - Verify heading *"Recover your account"* and supporting text.
   - Note the clear session revocation warning and the guidance regarding lost recovery codes.
   - Test blank submission and format validation errors.
   - Submit valid inputs: Verify the honest notice appears: *"Password recovery will be available when account recovery is connected."*

4. **Development Recovery Code Fixture**: [http://localhost:5173/dev-recovery-codes](http://localhost:5173/dev-recovery-codes)
   - Inspect the 10 synthetic codes rendered in the responsive 2-column monospace grid.
   - Click *"Copy all codes"*: Verify the button changes to *"✓ Copied to clipboard"*.
   - Click *"Download as text file"*: Verify that `breathewise-recovery-codes.txt` downloads cleanly without email or private IDs.
   - Check the acknowledgment checkbox: Verify the *"Continue"* button activates only after the box is checked.
