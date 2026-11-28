# BreatheWise CRUD Recovery & Complete UI Redesign Handoff

## 1. Proven CRUD Regression Cause & Resolution
- **Backend Verification:** `git diff HEAD -- backend/` was empty—no backend routes, schemas, or AI handlers were altered during the previous frontend revamp. All 15 backend CRUD/AI regression tests (`backend/tests/test_crud_semantics_and_guards.py`, `test_yoga_update_regression.py`, `test_transactional_crud_8d.py`) passed untouched.
- **Proven Frontend Root Causes Fixed in Checkpoint R0:**
  1. **Assistant Proposal `409` Conflict (`frontend/src/features/assistant/AssistantPage.tsx`):** `handleConfirmProposal` and `handleDiscardProposal` passed `coordinator.session.revision` (conversation session/policy revision) to `applyProposal()` and `rejectProposal()` instead of the authoritative workflow revision (`workflowRevision`). Whenever `Ask before saving` was toggled (`session.revision = 2`) or a multi-turn clarification ran (`workflow_revision = 2`, `session.revision = 1`), clicking Confirm/Discard returned **`HTTP 409 {"detail":"Stale workflow revision..."}`** against the live backend (`127.0.0.1:8000`). Fixed by storing `workflowRevision` in `ConversationMessageItem` (`useConversationCoordinator.ts`) and passing `workflowRevision` from `AssistantPage.tsx`.
  2. **Per-Turn Household Timezone Forwarding (`frontend/src/features/planner/voice/useConversationCoordinator.ts`):** `submitFinalizedConversationTurn` omitted `timezone: householdTimezone`, fixed by passing `timezone: householdTimezone`.
  3. **Clarification Meta-Text Leak (`frontend/src/features/assistant/AssistantPage.tsx`):** Clarification review cards displayed internal reasoning (`clar.question`) instead of user-facing `clar.assistant_message || latestAssistantMessage.text`.
  4. **Planner Multi-Day Visibility & Form Submission (`frontend/src/features/planner/PlannerPage.tsx`, `ActivityFormModal.tsx`):**
     - Added explicit `type="submit"` to the primary form `<Button>` in `ActivityFormModal.tsx` and explicit `clear_fields: ['scheduled_date']` when switching a live `date_only` item to `exact_time`.
     - Restored `"Selected day"`, `"All upcoming & future"`, and `"Unscheduled"` scope tabs in `PlannerPage.tsx` and switched `"View in planner"` links in `AssistantPage.tsx` to navigate to `/planner?date=YYYY-MM-DD` (so tomorrow/future exercises are immediately visible without manual day stepping).
     - Reset `createIdempotencyKey` after live creation to ensure subsequent creates use a fresh `Idempotency-Key`.
  5. **Assistant Speech Playback (`useSpeechPlayer.ts`, `useConversationCoordinator.ts`):** Fixed stale `speechPlayer` closure state (`speechPlayerRef`) in `executeTurn` and added graceful browser `window.speechSynthesis` fallback strictly when Kokoro TTS (`127.0.0.1:7861`) is unavailable (`503`/`502`/`504`/network error), while keeping Kokoro TTS primary.

---

## 2. Navigation, Assistant, Homepage & Signed-In Redesign Summary
- **Single Collapsible Navigation (`DualRailSidebar.tsx`, `DualRailSidebar.css`, `HouseholdShell.tsx`, `AdminDashboardPage.css`, `tokens.css`):**
  - Replaced duplicated dual-rail + inset panel with one collapsible `#18191C` sidebar (`248px` expanded / `72px` collapsed via shared `--bw-sidebar-expanded-width` & `--bw-sidebar-collapsed-width` CSS tokens; no hover-driven width jumps).
  - Preserved exact order (`Overview`, `Assistant`, `Planner`, `Journeys`, `Home Air` with separate disclosure toggle & nested `<a href>` links for `Action plan` and `Filters`), quieter secondary `Household` & `Profiles` group, and single utility footer (`Settings` + `Sign out`).
  - Responsive behavior: `>= 1200px` remembers expanded/collapsed state in `localStorage`; `768–1199px` defaults collapsed without overwriting desktop preference and opens expanded cleanly as an overlay; `< 768px` unmounts the desktop sidebar and uses a `56px` mobile top bar + WAI-ARIA `role="dialog" aria-modal="true"` drawer with focus trap, `inert` background, `Escape` closing, and focus restoration. Fixed `#hash` navigation in `frontend/src/app/App.tsx`.
- **Centred Conversational Assistant (`AssistantPage.tsx`, `AssistantPage.css`):**
  - Preserved `<SpeakingOrb />` (`frontend/src/components/SpeakingOrb.tsx`, `src/vendor/speaking-orb/`) untouched; removed all `.say()` calls.
  - Zero reserved sidebar width (drawer overlays safely), deterministic horizontal/optical centering across `320px–2047px+`, bounded square orb stage (`clamp(220px, 34dvh, 330px)`), truthful live status pill, conversational stream with **user spoken words right-aligned (no quotes, `#F2F4F1` natural color)** and **assistant responses left-aligned**, centered inline `Type instead` composer (`Enter` sends, `Shift+Enter` newline, zero word/length gate), operation-specific review cards (`workflowRevision`), and two-column review layout on desktop (`>= 980px`) with scrollable stacking on mobile/short viewports.
- **Public Homepage Redesign (`LandingPage.tsx`, `LandingPage.css`, `FloatingNavbar.tsx`):**
  - 1200px aligned header with mobile disclosure menu, forest hero with `Breathe easier, together.`, `Get started` / `See how it works`, visible `Pause motion` toggle, illustrative example preview card, smog-city context section, asymmetric Planner / Journeys / Home Air capability cards (no missing `.mp4` requests), decorative visual-only Orb section, 3-step `How it works`, `Our approach` boundary cards, and clear-sky closing CTA + `Footer`.
- **Signed-In Pages & Protected Login (`AdminDashboardPage.tsx`, `MemberDashboardPage.tsx`, `TodayScheduleCard.tsx`, `PlannerPage.css`, `JourneysPage.css`):**
  - Verified `LoginPage.tsx` and `LoginPage.css` match previous visual presentation cleanly (`main.css` adds no conflicting global control rules).
  - Added real `TodayScheduleCard` (`fetchActivitiesList` for today) on `AdminDashboardPage` and `MemberDashboardPage`, restrained `144–156px` headers across Overview/Planner/Journeys, and consistent `24–32px` desktop / `16px` mobile workspace padding.

---

## 3. Route Map, Endpoints & Mock Flags
- **Public Routes:** `/` (`/welcome`), `/login`, `/register`, `/recover`
- **Onboarding (Authenticated):** `/onboarding/household`, `/onboarding/household/create`, `/onboarding/household/join`
- **Workspace (Authenticated + Household):** `/dashboard`, `/household/admin`, `/household/member`, `/assistant` (`/assistant/conversation`, `/assistant/tools`), `/planner` (`/activities`), `/journeys`, `/home-air`
- **Dev Fixtures (`import.meta.env.DEV` only):** `/dev-*` and `?fixture=1` on workspace routes.
- **Mock Flags (`frontend/src/shared/featureFlags.ts`):** `VITE_USE_MOCKS`, `VITE_MOCK_PLANNER`, `VITE_MOCK_ASSISTANT`, `VITE_MOCK_JOURNEYS`, `VITE_MOCK_HOME_AIR` (all false/unset in live mode).
- **Backend Gaps Preserved Honestly:** `home-air` endpoints do not exist on backend and `journeys` only implements `/activities/{id}/travel-consent`; both pages display explicit unavailable notices on `404`/`501` in live mode rather than falling back to mocks.

---

## 4. Verification Results & Blockers

| Check | Outcome | Details |
| --- | --- | --- |
| Live Manual CRUD (`127.0.0.1:8000`) | **PASSED** | Verified `POST /activities` (`201`), `PATCH /activities/{id}` (`200`), stale-version `409`, readback `GET` (`200`), `PATCH status=cancelled` (`200`), `POST /permanent-delete` (`200`). |
| Live Assistant CRUD (`127.0.0.1:8000` + LM Studio) | **PASSED** | Verified `ask_before_saving=True` + clarify -> propose (`sess_rev=2, wf_rev=2`) -> `applyProposal` create (`200`) -> query (`query_result`) -> update apply (`200`) -> cancel apply (`200`). |
| `backend/.venv/bin/pytest` (15 CRUD/AI tests) | **PASSED** | `15 passed` in `0.09s` (`test_crud_semantics_and_guards.py`, `test_yoga_update_regression.py`, `test_transactional_crud_8d.py`). |
| `cd frontend && npm run lint` | **PASSED** | `oxlint src`: `0` errors (`36` warnings) across `71` files. |
| `cd frontend && npm run build` | **PASSED** | `tsc -b && vite build` succeeded cleanly. |
| Contrast Audits (`calc_contrast.cjs`, `calc_hero_contrast.cjs`) | **PASSED** | `ALL PAIRS PASS WCAG AA`. |
| Frontend Unit Tests (`tests/*.test.ts`) | **PASSED** | `9 passed, 0 failed` (including `routingAndTime.test.ts`, `pcmWavEncoder.test.ts`, `utteranceEndpointing.test.ts`). |
| Local Services Probe | **PARTIAL** | FastAPI (`8000`) & LM Studio (`1234`) active (`200`); Moonshine (`8178`) & Kokoro (`7861`) offline (`000`) during run (browser `window.speechSynthesis` fallback covers TTS cleanly while Kokoro is offline; live mic->Moonshine STT audio capture requires `tools/moonshine_service`). |
| Chrome DevTools Browser Matrix | **BLOCKED** | `chrome_devtools` could not connect (`Could not find DevToolsActivePort for chrome at /Users/herilvyas/Library/Application Support/Google/Chrome/DevToolsActivePort`). DOM bounding-rect centering, mobile drawer, and 200% zoom rendering require enabling `chrome://inspect/#remote-debugging` in Chrome. |

---

## 5. Exact Local Startup Commands
1. **PostgreSQL:** `docker compose up -d postgres`
2. **Backend API:** `cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000`
3. **Moonshine STT (port 8178) & Kokoro TTS (port 7861):** Run `tools/moonshine_service` on `8178` (`tools/bw-stt`) and `tools/kokoro_service` on `7861` (plus LM Studio on `1234`).
4. **Frontend Vite Dev Server:** `cd frontend && npm run dev`
