# Phase 1A.3 Handoff: Household Onboarding UI

**Iteration**: Iteration 1 (Foundation)  
**Phase**: Phase 1A.3 (Follows Phase 1A.2)  
**Completed**: 21 November 2026  
**Status**: Complete — Ready for Phase 1A.4 (Household Administrator Dashboard)

---

## 1. What Changed

1. **Webpage Title Updated**:
   - Updated `frontend/index.html` title from `vite-temp` to **`BreatheWise`**.

2. **Password Length Requirement Updated**:
   - Updated [`frontend/src/shared/passwordPolicy.ts`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/shared/passwordPolicy.ts) from 15 characters to a basic **8 characters** (`minLength: 8`, `maxLength: 128`), allowing spaces, numbers, and symbols without arbitrary uppercase/symbol composition constraints.

3. **Household Onboarding Screens Implemented**:
   - **Onboarding Choice Screen** (`/onboarding/household`):
     - Displays heading *“Bring your household together”* and supporting text *“Create a shared space for your household, or join one you’ve been invited to.”*
     - Clear informational banner: *“Each adult uses their own account. Sharing preferences are managed separately.”*
     - Two distinct choice cards with hover/focus states: **“Create a household”** (navigates to `/onboarding/household/create`) and **“Join a household”** (navigates to `/onboarding/household/join`).
     - Back button returns to `/login`.
   - **Create Household Screen** (`/onboarding/household/create`):
     - Displays heading *“Create your household”* and supporting note *“You’ll manage household membership. Each adult controls their private information.”*
     - **Household Name Input**: Labeled, placeholder example, required, rejects whitespace-only inputs, trimmed on submit, 120-character maximum limit. Does not require a globally unique name.
     - **Time Zone Selector**: Labeled native select defaulting to browser's detected IANA time zone (e.g. `Asia/Kolkata`) with comprehensive global list. Never asks for device geolocation permissions or physical addresses.
     - Form validation focuses the first invalid field upon error.
     - Honest feedback on submission: *“Household creation will be available when household setup is connected.”*
   - **Join Household Screen** (`/onboarding/household/join`):
     - Displays heading *“Join your household”* and supporting copy *“Enter the invitation code provided by your household administrator.”*
     - Opaque token/code input allowing paste, trimming accidental whitespace without assuming fixed code patterns.
     - Required field validation and error announcement.
     - Explicitly explains: *“Reviewing an invitation does not automatically join. You will inspect the household name and role before confirming.”*
     - Honest feedback on review: *“Invitation review will be available when household setup is connected.”*
   - **Development Onboarding Fixture Screen** (`/dev-onboarding-fixture`):
     - Only accessible in development mode (`import.meta.env.DEV`).
     - Allows visual inspection of:
       1. **Review & Accept State**: Displays household name ("Greenwood Residence"), offered role ("Adult Member"), expiration countdown, sharing policy, and explicit "Join household" and "Cancel" buttons.
       2. **Completed State**: Shows inline confirmation panel explaining that membership is active and dashboard will connect in Phase 1A.4/1A.5.
       3. **Expired State**: Explains 7-day security expiry and advises requesting a fresh invitation.
       4. **Revoked/Unavailable State**: Explains administrator revocation or cancellation.
       5. **Already Member State**: Informs the user they are already participating.

4. **Client-Side Routing Updated** ([`frontend/src/app/App.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/app/App.tsx)):
   - Connected `/onboarding/household`, `/onboarding/household/create`, `/onboarding/household/join`, and `/dev-onboarding-fixture`.
   - Full browser Back/Forward and direct address bar navigation supported.

---

## 2. Files Created and Changed

- **Updated**:
  - `frontend/index.html` (Webpage title updated to BreatheWise)
  - `frontend/src/shared/passwordPolicy.ts` (Minimum length set to 8 characters)
  - `frontend/src/app/App.tsx` (Integrated onboarding routes)
- **Created**:
  - `frontend/src/shared/timezones.ts` (Curated IANA time zone list and browser detection)
  - `frontend/src/features/onboarding/Onboarding.css` (Onboarding choice cards, select input, invitation panels)
  - `frontend/src/features/onboarding/OnboardingChoicePage.tsx`
  - `frontend/src/features/onboarding/CreateHouseholdPage.tsx`
  - `frontend/src/features/onboarding/JoinHouseholdPage.tsx`
  - `frontend/src/features/onboarding/DevOnboardingFixturePage.tsx`
  - `docs/iteration-1/phase-1a.3-handoff.md`

---

## 3. Connected API Behavior vs Frontend-Only Behavior

- **Frontend-only subphase**: No real backend endpoints or database migrations were created.
- Submitting valid household creation or token review forms presents honest inline messages stating that backend setup connects in subsequent phases.
- No mock households, fake memberships, or arbitrary redirection to non-existent dashboards are generated.
- In production, development fixture routes (`/dev-recovery-codes` and `/dev-onboarding-fixture`) are excluded.

---

## 4. Time-Zone and Household-Name Decisions

1. **Household Name Limit**: Maximum 120 characters, allowing Unicode, letters, numbers, and common punctuation. Does not require public uniqueness.
2. **Time Zone**: Always represented as an authoritative IANA time zone string (e.g. `Asia/Kolkata`), not fixed UTC offsets, to handle seasonal daylight saving transitions accurately.

---

## 5. Checks Performed and Observed Results

1. **TypeScript Type Checking & Production Build**:
   ```bash
   cd frontend && npm run build
   ```
   *Result*: **Passed**. Built 30 modules into production bundle with **0 type errors**.
2. **Linting**:
   ```bash
   cd frontend && npm run lint
   ```
   *Result*: **Passed**. `oxlint src` inspected 13 files with **0 errors and 0 warnings**.
3. **Backend Sanity**:
   - Backend `.venv`, Compose configuration, and database files were preserved untouched.

---

## 6. Manual Visual Review Instructions

Start the frontend server:
```bash
cd frontend
npm run dev
```

Visit the following URLs in your browser:

1. **Webpage Title**:
   - Look at the browser tab title: Verify it reads **`BreatheWise`**.
2. **Registration Password Policy** ([http://localhost:5173/register](http://localhost:5173/register)):
   - Check the hint text under password: *"Use at least 8 characters. Spaces, numbers, and symbols are welcome."*
   - Verify an 8-character password is now valid.
3. **Onboarding Choice** ([http://localhost:5173/onboarding/household](http://localhost:5173/onboarding/household)):
   - Check the two choice cards: "Create a household" and "Join a household".
   - Click "Create a household": Verifies navigation to `/onboarding/household/create`.
   - Click browser Back, then click "Join a household": Verifies navigation to `/onboarding/household/join`.
4. **Create Household Form** ([http://localhost:5173/onboarding/household/create](http://localhost:5173/onboarding/household/create)):
   - Verify that your local browser time zone is selected by default in the dropdown.
   - Leave the name empty and submit: Notice error *"Please enter a household name."* and focus shift.
   - Enter a valid name (e.g., `The Sharma Residence`) and submit: Check the honest status notice: *"Household creation will be available when household setup is connected."*
5. **Join Household Form** ([http://localhost:5173/onboarding/household/join](http://localhost:5173/onboarding/household/join)):
   - Test empty submission error (*"Please enter an invitation code or token."*).
   - Enter a token and submit: Check the honest status notice: *"Invitation review will be available when household setup is connected."*
6. **Development Onboarding Fixture** ([http://localhost:5173/dev-onboarding-fixture](http://localhost:5173/dev-onboarding-fixture)):
   - Toggle **1. Review & Accept**: Review household name, role, expiration, and notice that reviewing is not automatic joining. Click "Join household" to see the completion panel.
   - Toggle **2. Expired**: Inspect the 7-day expiration guidance.
   - Toggle **3. Revoked**: Inspect the administrator cancellation notice.
   - Toggle **4. Already Member**: Inspect the participant feedback.
