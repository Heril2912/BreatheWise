# Conversational Consent & Simple Daily Home Handoff

## Summary of Changes

### 1. Backend Consent & Contextual Proposal Resolution
- [backend/app/ai/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py): Added optional `ask_before_saving: bool | None = None` to `ConversationSessionStartPayload` so new sessions created by the frontend can default to `True` while preserving existing backend tests that omit it.
- [backend/app/ai/conversation_service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/conversation_service.py): Passed `ask_before_saving` into `get_or_create_active_conversation` and `start_or_resume_session` when creating a new `Conversation` row (preserving resumed session policy).
- [backend/app/ai/router.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/router.py): Passed `ask_before_saving=payload.ask_before_saving` in both session start/resume endpoints.
- [backend/app/ai/turn_orchestrator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/turn_orchestrator.py):
  - Fixed `_record_turn_pair` so `conv.active_workflow_id` is persisted on `awaiting_confirmation` / `clarify` and cleared on `applied` / `rejected`.
  - Fixed `ProposalRejectResponse` handling (`getattr(rej_res, "workflow_revision", active_wf.revision)`).
  - Added contextual `"done"` to `_CONFIRM_RE` (only when a pending proposal exists), expanded `_REJECT_RE` (`"not now"`, `"don't do it yet"`, `"skip"`, etc.), guarded uncertain `"Yes?"` (`_UNCERTAIN_CONFIRM_RE`), prevented bare `"yes"` without a pending proposal from calling the LLM (`_NO_PENDING_CONFIRM_RE`), and rejected superseded pending proposals when the user revises a draft in-flight.
- [backend/app/ai/service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/service.py): Fixed `_apply_authoritative_relative_date` (`if op.scheduled_date is not None`) and fell back to `context.original_request_text` when clarification replies omit the relative date.
- [backend/tests/test_conversational_consent_and_dates.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_conversational_consent_and_dates.py): Added 4 focused tests covering contextual `"done"`, `"not now"`, uncertain `"Yes?"`, bare `"yes"` with no pending draft, superseding revised drafts, toggle-off safety, and relative-date grounding.

### 2. Single-Column Inline Assistant & Consent Preference
- [frontend/src/api/assistant.ts](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/api/assistant.ts): Added optional `ask_before_saving?: boolean` to `startOrResumeConversationSession`.
- [frontend/src/features/planner/voice/useConversationCoordinator.ts](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/voice/useConversationCoordinator.ts): Added per-user/household `localStorage` persistence (`bw_ask_before_saving:...`, defaulting `true`), exposed `preferredAskBeforeSaving`, and ensured `setAskBeforeSaving` only persists after `PATCH .../policy` succeeds and restores prior state on failure.
- [frontend/src/features/assistant/AssistantPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/assistant/AssistantPage.tsx) & [AssistantPage.css](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/assistant/AssistantPage.css): Rebuilt as a single centered column (`max-width: 680px`), preserving `<SpeakingOrb />`, right-aligned user turns without quotes, inline proposal prompts with discreet `Confirm` / `Not now` buttons (hidden once resolved or superseded), inline query lists, scroll-position preservation with `"New message ↓"`, and no initial `STARTER_PROMPTS` chips.

### 3. Compact Daily Agenda as Signed-In Home, Simplified Schedule & Form
- [frontend/src/features/planner/DailyAgendaView.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/DailyAgendaView.tsx) & [DailyAgendaView.css](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/DailyAgendaView.css): Created the shared chronological daily agenda (`"Your day, together."`, `"Time not set"` for `date_only`, collapsed `"No date yet"`, collapsed `Completed`, Busy-only blocks showing timing + `"Busy"`, discreet `•••` row menu, and batch selection tucked behind `More -> Select activities`).
- [frontend/src/features/planner/PlannerPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/PlannerPage.tsx): Delegates `/planner` (`Schedule`) to `DailyAgendaView` (`mode="schedule"`).
- [frontend/src/features/planner/ActivityFormModal.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/ActivityFormModal.tsx): Simplified live mode to `Title`, `Date`, optional `Time` (`"Time not set"` / `"No date yet"`), default visibility summary, and `"More details"` disclosure.

### 4. Household Destination, Simplified Nav & Reduced Landing Page
- [frontend/src/features/navigation/DualRailSidebar.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/navigation/DualRailSidebar.tsx): Updated primary navigation labels to **Home** (`/`), **Assistant** (`/assistant`), **Schedule** (`/planner`), **Household** (`/household`), **Journeys** (`/journeys`), and **Home Air** (`/home-air`).
- [frontend/src/features/household/AdminDashboardPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/AdminDashboardPage.tsx) & [MemberDashboardPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/MemberDashboardPage.tsx): Removed giant photo banner and `TodayScheduleCard`; set `activeNav="household"`.
- [frontend/src/features/landing/LandingPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/landing/LandingPage.tsx) & [FloatingNavbar.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/components/FloatingNavbar.tsx): Removed Sharma Residence sample preview card and demo bloat; updated hero to **"A little planning. A better everyday."** / **"Keep your household's plans, journeys, and home-air tasks together."**; single `"Open app"` action when signed in on `/about` or `/welcome`.
- [frontend/src/app/App.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/app/App.tsx): Made `/` auth-aware (signed-in -> `DailyAgendaView` Home; signed-out -> `LandingPage`), added `/household`, `/about`, and `/welcome` routes.

## Verification Results
- **Backend pytest (`backend/.venv/bin/pytest`):** 28/28 passed across `test_phase6a1_conversation_sessions.py`, `test_phase6a2_finalized_turns.py`, `test_conversational_consent_and_dates.py`, `test_crud_semantics_and_guards.py`, and `test_yoga_update_regression.py`.
- **Frontend lint/build/contrast/unit tests:**
  - `npm run lint`: 0 errors (36 warnings)
  - `npm run build` (`tsc -b && vite build`): 0 errors, built cleanly
  - `node scripts/calc_contrast.cjs` & `node scripts/calc_hero_contrast.cjs`: ALL PAIRS PASS WCAG AA
  - `node --experimental-strip-types --test tests/*.test.ts`: 9/9 passed
- **Live Backend + LM Studio (`qwen/qwen3-4b-2507`) E2E:** Verified session start with `ask_before_saving=True`, Turn 1 propose (`awaiting_confirmation`, 0 saved activities before confirmation), Turn 2 contextual `"yes"` (`applied`, 1 saved activity), Turn 3 update + clarify + `"not now"` (`rejected`, saved activity untouched), and Turn 5/6 `"Cancel Yoga"` -> `"done"` (`applied`, `"Cancelled your activity."`).
- **Not verified in this run:** Live browser UI inspection via Chrome DevTools (previously blocked by missing `DevToolsActivePort`) and live Moonshine/Kokoro speech servers.
