# BreatheWise Iteration 6 — Phase 5 Consolidated Handoff (5A + 5B + 5C)

## 1. Completion Status, Branch & HEAD
- **Phase 5 (5A + 5B + 5C):** Complete.
- **Branch:** `main` (`main...origin/main`)
- **HEAD:** `0c53fc1` (with Phase 5C changes applied in working tree)

## 2. Consolidated Behavior Across 5A, 5B & 5C
- **5A (Inline Review & Actionable Choices):**
  - `AssistantProposeResponse.environmental_review` is populated by `evaluate_proposal_environment` for `create_activity` proposals and rendered inline inside `.bw-voice-proposal-card--inline` in `AssistantPage.tsx`.
  - Displays review/air-quality badge, advice severity (separate from official US EPA category), recommendation, AQI value & convention (`US_EPA`), coverage, and a `<details>` disclosure for retrieval time, validity window, and evidence IDs.
  - Actions: **Keep original plan** (`applyProposal`), **Review indoor option** / **Review another time** (composer prefill for grounded revision), and **Discard** (`rejectProposal`, never cancelling saved activities).
- **5B (Relevant Updates, Bounded Upcoming Reassessment, Lifecycle & Speech):**
  - `evaluate_update_proposal_environment` triggers only on `scheduled_date`, `scheduled_start`, `scheduled_end`, `location`, or `activity_context.setting` changes; description-only updates, cancellations, and queries skip forecast lookup.
  - `reassess_upcoming_activities` enforces centralized bounds: `UPCOMING_HORIZON_DAYS = 5`, `UPCOMING_MAX_ACTIVITIES = 10`, `UPCOMING_MAX_PROVIDER_REQUESTS = 4`, grouping requests by place key and never mutating activities.
  - `compute_advice_basis_key` and `should_resurface_dismissed_advice` deduplicate by semantic basis and resurface only on material environmental changes.
  - `SpeechFormatter.format_proposal` appends explicit-review or forecast-unavailable notices without claiming saved/updated or safe conditions.
- **5C (Read-Only Environmental Questions & Conditional Home Guidance):**
  - `AssistantEnvironmentalReadResponse` (`result_kind = "environmental_read"`) provides a dedicated read-only route via `classify_environmental_question` and `answer_environmental_question` in `router.py` without mutating activities or touching pending proposals.
  - Weather and AQI retain independent availability and failure states (`weather_available`, `aqi_available`).
  - `build_conditional_home_guidance` uses `epa-air-cleaners-home-2024` (`https://www.epa.gov/indoor-air-quality-iaq/guide-air-cleaners-home`) to distinguish source control, conditional ventilation, and supplemental particle filtration without assuming purifier ownership.

## 3. Files Changed
- `backend/app/ai/schemas.py`
- `backend/app/ai/workflow_service.py`
- `backend/app/ai/environmental_evaluator.py`
- `backend/app/ai/environmental_pipeline.py`
- `backend/app/ai/router.py`
- `backend/app/ai/speech_formatter.py`
- `frontend/src/api/assistant.ts`
- `frontend/src/features/assistant/AssistantPage.tsx`
- `frontend/src/features/assistant/AssistantPage.css`
- `docs/iteration-6/phase-5-handoff.md`

## 4. Verification & Environment Limitations
- **Backend deterministic tests:** `test_environmental_evaluator_4a.py`, `test_environmental_pipeline_4b.py`, `test_environmental_acceptance_4c.py`, `test_typed_loop_end_to_end.py` → **20 passed, 1 warning**.
- **Frontend:** `npx tsc --noEmit && npm run build` → **passed** (`tsc -b` + `vite build`).
- **Live PostgreSQL / LM Studio / Open-Meteo / Browser:** Unavailable in sandbox; live weather provider is not configured in this environment.
