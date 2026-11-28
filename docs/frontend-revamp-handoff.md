# BreatheWise Frontend Revamp Handoff

## 1. Discovered Paths
- **Active Frontend App (Updated):** `/Users/herilvyas/Desktop/BreatheWise/frontend`
- **Reference Revamp Package (Preserved Untouched):** `/Users/herilvyas/Desktop/BreatheWise/frontend-1`
- **Backend Application (Preserved Untouched):** `/Users/herilvyas/Desktop/BreatheWise/backend`
- **Local Speech Tooling:** `/Users/herilvyas/Desktop/BreatheWise/tools/bw-stt`

---

## 2. Implementation Checkpoints Completed

### Checkpoint 1 — Baseline & Contract Audit
- Audited `backend/app/` (`identity`, `households`, `planner`, `journeys`, empty `home_air`, and `ai/` voice/workflow orchestrator) against `frontend-1/`.
- Identified key mismatches resolved during integration:
  - Backend enforces `PASSWORD_MIN_LENGTH = 8` (`backend/app/core/config.py`) and does **not** implement `GET /api/v1/auth/config` (`frontend-1` defaulted to 12 and called `fetchAuthConfig()`).
  - Backend AI/voice routes live under `/api/v1/households/{id}/assistant/conversations/sessions*`, `/transcribe`, `/synthesize-speech`, and `/proposals/{id}/apply|reject` (using LM Studio, Moonshine STT, and Kokoro TTS — not Gemini or `/api/v1/assistant/interpretations`).
  - Backend Planner routes live under `/api/v1/households/{id}/activities*` rather than `/planner/activities`.
  - Backend `home_air` has no endpoints and `journeys` only exposes `/activities/{id}/travel-consent`.

### Checkpoint 2 — Design Tokens, Shared UI, Media, Landing, Auth & Onboarding
- Installed `@fontsource/inter@^5.3.0` and `@fontsource/jetbrains-mono@^5.3.0` in `frontend/package.json`.
- Adopted Graphite/Cloud White/Sunshine Yellow tokens and base CSS (`frontend/src/styles/tokens.css`, `frontend/src/styles/main.css`), Speaking Orb custom element (`frontend/src/vendor/speaking-orb/` + MIT license + `README.md` attribution), and contrast scripts (`frontend/scripts/calc_contrast.cjs`, `calc_hero_contrast.cjs`).
- Copied all 16 verified media assets into `frontend/public/images/` and added a `paused?: boolean` control to `frontend/src/components/VideoPlayer.tsx`.
- Created `frontend/src/shared/dateTime.ts` for household-timezone date/time formatting and UTC ISO conversion.
- Integrated `frontend/src/features/{landing,login,auth,onboarding}/`:
  - `LandingPage.tsx`: replaced references to missing `feature-planner.mp4` / `feature-journeys.mp4` with `.jpg` images, added an accessible `Pause motion` / `Play motion` toggle, and routed feature cards for signed-out visitors via `/login?returnTo=...`.
  - Updated error banners across `LoginPage.tsx`, `RegisterPage.tsx`, and `RecoverPage.tsx` to dark-graphite `status-banner-error` styling; retained `minLength = 8` in `frontend/src/shared/passwordPolicy.ts`.

### Checkpoint 3 — Navigation, Dashboards, Planner, Journeys & Home Air
- Integrated `DualRailSidebar.tsx`, `HouseholdShell.tsx`, `AdminDashboardPage.tsx`, and `MemberDashboardPage.tsx`:
  - Fixed `homeAirCounts.ts` race condition using household-scoped `requestGeneration`, added `clearHomeAirCounts()`, and emitted `null` on errors (`404`/`501`) rather than stale/fake counts.
  - Wired `onSignOut`, household switcher (`availableHouseholds`, `onSelectHousehold`), and fixed dark-graphite alert/guardian-banner contrast in dashboards.
- Rewired `frontend/src/features/planner/PlannerPage.tsx` and `ActivityFormModal.tsx` to real `/api/v1/households/{id}/activities*` endpoints (dated + unscheduled queries, search & status filters, optimistic `expected_version` with `409` reload comparison preserving unsaved edits, complete/reopen/cancel/permanent-delete, progress logs, child profiles via `getChildProfiles`, household timezone dates, and user/household-scoped draft handoff `PLANNER_DRAFT_STORAGE_KEY`), preserving `?fixture=1` fixture mode.
- Integrated `JourneysPage.tsx` (`JourneyFormModal.tsx`, `api/journeys.ts`) and `HomeAirPage.tsx` (`ActionFormModal.tsx`, `FilterFormModal.tsx`, `api/homeAir.ts`) with real household context/members and removed silent mock fallbacks so live mode displays an honest unavailable banner on `404`/`501` while DEV `?fixture=1` stays inspectable.

### Checkpoint 4 — AI Assistant & App Routing
- Added `CancelActivityPreview` to `ValidatedPreviewOperation` in `frontend/src/api/assistant.ts` and added `ManualCreateActivityPayload`/`ManualUpdateActivityPayload` fields (`subject_child_id`, `scheduled_end`).
- Updated `frontend/src/features/planner/voice/useConversationCoordinator.ts` to accept `householdTimezone` (forwarded to `startOrResumeConversationSession`) and return turn success directly from `executeTurn`/`submitTypedTurn`.
- Implemented `frontend/src/features/assistant/AssistantPage.tsx` & updated `AssistantPage.css`:
  - Pure-black `#000000` full-screen voice-first layout with `<SpeakingOrb />` driven exclusively by real coordinator/speech states (`listening` | `thinking` | `done` | `speaking` and live `audioLevel`) without `orbRef.say()` or `window.speechSynthesis`.
  - Connects Moonshine STT (`useContinuousCapture`), LM Studio finalized conversation turns (`useConversationCoordinator`), and Kokoro TTS (`useSpeechPlayer`).
  - Supports Start/End conversation, Pause/Resume mic, Mute/Unmute speaker, Stop audio, `Ask before saving changes` policy toggle, `Type instead` popover (accepting short replies like `"yes"`, `"no"`, `"8 AM"` with no word/length rejection filter), `Retry turn` / `Reconcile` / `Retry voice playback` recovery controls, compact review cards for all 7 `ValidatedPreviewOperation` mutations + `query_result` + `clarify`, `applyProposal`/`rejectProposal`, `"Edit in planner"` scoped draft handoff, `DualRailSidebar` drawer (`isDrawerOnly`), and `?fixture=1` preview mode.
- Wired `frontend/src/app/App.tsx` across public, auth, onboarding, live workspace, legacy aliases (`/activities`, `/assistant/conversation`, `/assistant/tools`), and DEV fixture routes without `fetchAuthConfig()` and without `setState` during render.
- Updated `frontend/src/api/CONTRACTS.md` to match verified backend routes and schemas.

---

## 3. Changed & Added Files Inventory

### Modified Tracked Files
- `README.md` (added Speaking Orb third-party MIT attribution)
- `frontend/package.json`, `frontend/package-lock.json` (`@fontsource/inter`, `@fontsource/jetbrains-mono`)
- `frontend/src/styles/tokens.css`, `frontend/src/styles/main.css`
- `frontend/src/app/App.tsx`
- `frontend/src/api/assistant.ts`
- `frontend/src/features/planner/voice/useConversationCoordinator.ts`
- `frontend/src/features/login/LoginPage.tsx`, `LoginPage.css`
- `frontend/src/features/auth/RegisterPage.tsx`, `RecoverPage.tsx`, `AccountSecurityModal.tsx`, `DevRecoveryFixturePage.tsx`, `RecoveryCodeCard.css`
- `frontend/src/features/onboarding/OnboardingChoicePage.tsx`, `CreateHouseholdPage.tsx`, `JoinHouseholdPage.tsx`, `DevOnboardingFixturePage.tsx`, `Onboarding.css`
- `frontend/src/features/household/HouseholdShell.tsx`, `AdminDashboardPage.tsx`, `AdminDashboardPage.css`, `MemberDashboardPage.tsx`, `ManagedProfilesSection.tsx`, `HouseholdPrivacyModal.tsx`

### Added Files
- `frontend/src/api/{CONTRACTS.md,homeAir.ts,journeys.ts,planner.ts}`
- `frontend/src/shared/{dateTime.ts,featureFlags.ts,routing.ts}`
- `frontend/src/vendor/speaking-orb/{LICENSE.txt,speaking-orb.js}`
- `frontend/scripts/{calc_contrast.cjs,calc_hero_contrast.cjs}`
- `frontend/src/components/{Button.css,Button.tsx,Card.tsx,DevDesignSystemPage.tsx,FloatingNavbar.tsx,Footer.tsx,Logo.tsx,PageHero.tsx,PasswordInput.tsx,SectionBand.tsx,SpeakingOrb.tsx,TextInput.tsx,VideoPlayer.tsx}`
- `frontend/src/features/landing/*`
- `frontend/src/features/navigation/*`
- `frontend/src/features/assistant/{AssistantPage.css,AssistantPage.tsx}`
- `frontend/src/features/planner/{ActivityFormModal.tsx,PlannerPage.css,PlannerPage.tsx}`
- `frontend/src/features/journeys/{JourneyFormModal.tsx,JourneysPage.css,JourneysPage.tsx}`
- `frontend/src/features/home-air/{ActionFormModal.tsx,FilterFormModal.tsx,HomeAirPage.css,HomeAirPage.tsx}`
- `docs/frontend-revamp-handoff.md`

### Media Inventory (`frontend/public/images/`)
- `auth-morning-light.jpg`, `auth-morning-light.mp4`
- `cta-clear-sky.jpg`, `cta-clear-sky.mp4`
- `feature-home-air.jpg`, `feature-home-air.mp4`
- `feature-journeys.jpg`
- `feature-planner.jpg`
- `hero-city-clear.jpg`, `hero-dawn-mist.jpg`, `hero-family-walk.jpg`, `hero-home-window.jpg`
- `hero-forest-light.jpg`, `hero-forest-light.mp4`
- `smog-city.jpg`, `smog-city.mp4`
*(Note: `feature-planner.mp4` and `feature-journeys.mp4` are absent from `frontend-1/public/images/` and are intentionally not referenced.)*

---

## 4. Routes & Mock Flags Summary
- **Public:** `/` (`/welcome`), `/login`, `/register`, `/recover`
- **Protected Onboarding:** `/onboarding/household`, `/onboarding/household/create`, `/onboarding/household/join`
- **Protected Workspace:** `/dashboard`, `/household/admin`, `/household/member`, `/planner`, `/activities` (alias to `PlannerPage`), `/assistant`, `/assistant/conversation` (alias to `AssistantPage`), `/assistant/tools` (legacy `TypedAssistantSection` inside `HouseholdShell`), `/journeys`, `/home-air`
- **DEV-Only (`import.meta.env.DEV`):** `/dev-design-system`, `/dev-recovery-codes`, `/dev-onboarding-fixture`, `/dev-onboarding-choice`, `/dev-sidebar-test`, `/dev-homeair-test`, `/dev-assistant-test`, `/dev-modal-privacy`, `/dev-modal-security`, plus `?fixture=1` on `/household/admin`, `/household/member`, `/planner`, `/activities`, `/assistant`, `/assistant/conversation`, `/journeys`, `/home-air`.
- **Mock Flags (`frontend/src/shared/featureFlags.ts`):** Controlled by `VITE_USE_MOCKS` or per-feature `VITE_MOCK_PLANNER`, `VITE_MOCK_ASSISTANT`, `VITE_MOCK_JOURNEYS`, `VITE_MOCK_HOME_AIR` (all unset/false in live mode), plus DEV `?fixture=1`.

---

## 5. Verification Results (Latest Runs After Final Code Edits)
- `cd frontend && npm run lint` (`oxlint src`): **PASSED** — 0 errors, 36 warnings across 70 files.
- `cd frontend && npm run build` (`tsc -b && vite build`): **PASSED** — bundle built cleanly (`dist/` generated in 130ms).
- `cd frontend && node scripts/calc_contrast.cjs`: **PASSED** — ALL PAIRS PASS WCAG AA.
- `cd frontend && node scripts/calc_hero_contrast.cjs`: **PASSED** — ALL PAIRS PASS WCAG AA.
- `cd frontend && node --experimental-strip-types --test tests/*.test.ts`: **PASSED** — 7 passed, 0 failed (`PreRollRingBuffer`, `encodeMonoWav16BitBytes`, `utteranceEndpointing` 5 cases).
- `cd frontend && npm run dev -- --host 127.0.0.1 --port 5173`: **STARTED cleanly** (`VITE v8.3.8 ready in 77 ms`); stopped cleanly after Chrome DevTools connection failed.

---

## 6. Remaining Blockers & Exact Local Startup Commands

### Observed Blockers
1. **Browser Automation Blocked:** `chrome_devtools` could not connect because Chrome remote debugging was not active (`Could not find DevToolsActivePort for chrome at /Users/herilvyas/Library/Application Support/Google/Chrome/DevToolsActivePort (ENOENT)`). Interactive desktop/mobile/zoom rendering and DOM overflow/console checks in Chrome remain unverified.
2. **Backend & Local AI Stack Offline During Check:** Health probes to `127.0.0.1:8000` (FastAPI), `127.0.0.1:8178` (Moonshine STT), `127.0.0.1:7861` (Kokoro TTS), and `127.0.0.1:1234` (LM Studio) all returned connection refused (`000`). Live API flows (login, household switch, Planner CRUD, Moonshine STT -> LM Studio turn -> Kokoro TTS -> Proposal apply) require starting these local services.

### Local Startup Commands
1. **PostgreSQL:**
   ```bash
   docker compose up -d postgres
   ```
2. **FastAPI Backend:**
   ```bash
   cd backend
   source .venv/bin/activate
   alembic upgrade head
   uvicorn app.main:app --reload --port 8000
   ```
3. **Local Speech & LLM Services (separate terminals / apps):**
   - Start **Moonshine STT** server on port `8178` (`tools/bw-stt`)
   - Start **Kokoro TTS** server on port `7861`
   - Start **LM Studio** local OpenAI-compatible server on port `1234`
4. **Frontend Vite Dev Server:**
   ```bash
   cd frontend
   npm run dev
   ```
   Open [http://localhost:5173](http://localhost:5173) (or append `?fixture=1` in DEV on workspace routes for fixture preview).
