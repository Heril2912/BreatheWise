# BreatheWise Iteration 6 — Phase 1C: Environmental Integration Contracts

## 1. Current Architecture & Contract Inventory
- **Provider & Prompt:**
  - `INTERPRETATION_PROMPT_VERSION = "2026-11-27.v10"` ([backend/app/ai/prompt.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/prompt.py#L15))
  - `INTERPRETATION_SCHEMA_VERSION = "2026-11-27.v6"` ([backend/app/ai/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py#L28))
  - `LMSTUDIO_MODEL = "qwen/qwen3-4b-2507"` ([backend/app/core/config.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/core/config.py#L43))
  - Provider adapter: [backend/app/ai/adapter.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/adapter.py) (flat wire schema).
- **Executable CRUD Families (Preserved):**
  - `create_activity`, `query_activities`, `update_activity`, `cancel_activity`
  - Dedicated cancellation path, backend-derived family mapping, at-most-one executable operation per turn.
- **Workflow, Proposal & Policy:**
  - `AssistantWorkflow`, `AssistantProposal`, `AssistantClarification` ([backend/app/ai/models.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/models.py))
  - `evaluate_conversation_action_policy` ([backend/app/ai/action_policy.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/action_policy.py#L56)) — deterministic policy hook where strong environmental advice can require confirmation (`AWAIT_CONFIRMATION`) before commit in a future phase.
  - `WorkflowService.apply_proposal` ([backend/app/ai/workflow_service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/workflow_service.py#L578)) — transactional mutation boundary.
  - `turn_orchestrator.py` ([backend/app/ai/turn_orchestrator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/turn_orchestrator.py)) — turn dispatch only; must NOT become a forecast/cache/rules module.
- **Household & Timezone:**
  - `Household.timezone` ([backend/app/modules/households/models.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/households/models.py#L22)).

## 2. Activity-Context Contract (Phase 2 / 6B Target)
- **Internal Typed Contract (`ActivityContext`):**
  - `setting`: `Literal["outdoor", "indoor", "unknown"]`
  - `category`: `Literal["walk", "run", "cycling", "play", "commute", "other", "unknown"]`
  - `evidence`: `list[str]` (bounded snippets from supplied user wording or valid source-turn references; max 3 items, no model-generated numeric confidence).
  - `qualifiers`: `dict[str, bool | str]` (only qualifiers needed for supported future rules, e.g. `stationary: bool`).
- **Separation of Setting vs. Category:**
  - Stationary cycling → `category="cycling"`, `setting="indoor"`.
  - Car commute → `category="commute"`, `setting="indoor"`.
  - `"Walk"` without sufficient context → `category="walk"`, `setting="unknown"` (not automatically outdoor).
- **Provider-to-Internal Mapping Example (Flat Wire Extension):**
  - Provider flat fields: `activity_setting: "outdoor" | "indoor" | "unknown" | null`, `activity_category: str | null`, `activity_setting_evidence: str | null`.
  - Mapped internally to `ActivityContext` during validation; never alters CRUD intent or authority.
- **Eligibility Table:**
  - `create_activity` + `setting == "outdoor"` → **Eligible** for environmental evaluation.
  - `create_activity` + `setting in ("indoor", "unknown")` → **Not needed** (no environmental call).
  - `query_activities`, `cancel_activity`, negated/hypothetical/clarify/no_action → **Not needed**.
  - `update_activity` → Deferred to later phase (relevant update reassessment).
- **Failure Policy:**
  - Invalid complete provider output → existing parse/repair/error path.
  - Independently invalid optional context → coerced to `setting="unknown"` without altering the CRUD command or fabricating outdoor context.

## 3. Resolved Place & Time Input Contract
- **Owner:** Future `EnvironmentalContextResolver` (outside `turn_orchestrator.py`).
- **Inputs:** `household_id`, `subject_id` (authorized), `household.timezone`, `activity_location` (optional user-supplied), `scheduled_start` / `scheduled_date`, `captured_request_clock` (UTC + local).
- **Outputs (`ResolvedPlaceTime`):**
  - `location_source`: `"activity_location" | "household_default" | "missing"`
  - `resolved_place`: `str | None` (never assume a city or invent an address; household location is not automatically the activity location if user specified another place).
  - `timezone`: `str` (IANA timezone from household/resolved place).
  - `schedule_basis`: `"exact_instant" | "date_only" | "unscheduled"`
  - `scheduled_start_utc`: `datetime | None`
  - `scheduled_date_local`: `date | None`
  - `duration_known`: `bool` (unknown duration remains unknown).
- **Privacy:** Private conversation text is never copied into forecast facts.

## 4. Shared Forecast Fact Contract (Phase 3 / 6C Target)
- **Normalized `ForecastFact`:**
  - `provider_id`: `str`
  - `model_id`: `str | None`
  - `requested_location`: `str`
  - `returned_grid_location`: `str | None`
  - `data_kind`: `Literal["forecast", "observation", "model_estimate"]`
  - `aqi_convention`: `str` (explicit, e.g. `"US_EPA"` or `"NAQI"`; never relabelled interchangeably)
  - `variables`: `dict[str, float | None]` with `units: dict[str, str]` (missing values are `None`, never `0`)
  - `sample_valid_times`: `list[datetime]`
  - `coverage_start`: `datetime`, `coverage_end`: `datetime`
  - `retrieved_at`: `datetime` (download time ≠ issue time ≠ sample valid time)
  - `issued_at`: `datetime | None`
  - `expires_at`: `datetime`
  - `attribution`: `str`
  - `limitations`: `list[str]`
- **Cache Interface Requirements:**
  - Shared across household members for public forecast facts; keyed by `(provider_id, aqi_convention, grid_location, variables, coverage_window)`.
  - Freshness (`expires_at`) and coverage checked independently on access.
  - No provider adapter, network request, cache table, or Redis service in Phase 1C.

## 5. Environmental Evaluation & Proposal Linkage
- **`EnvironmentalEvaluation`:**
  - `evaluation_id`: `UUID`
  - `proposal_id`: `UUID`, `workflow_revision`: `int`, `target_activity_version`: `int | None`
  - `state`: `Literal["not_needed", "evaluated", "insufficient_context", "partial_unavailable", "stale"]`
  - `resolved_place_time`: `ResolvedPlaceTime`
  - `forecast_ref`: `str | None`, `rule_version`: `str`
  - `recommendation`: `str | None`
  - `action_choices`: `list[Literal["approve_original", "revise_schedule", "discard_proposal", "dismiss_advice"]]`
  - `evaluated_at`: `datetime`, `expires_at`: `datetime | None`
- **Lifecycle & Concurrency:**
  - Evaluation never writes activities or implies an activity is saved.
  - Approving original values → `WorkflowService.apply_proposal` (provider I/O remains outside the short mutation transaction).
  - Choosing an alternative → revises the proposal under existing rules.
  - Discarding an unsaved proposal ≠ cancelling a saved activity.
  - Dismissing advice does not approve or reject the activity.
  - Strong advice hook: `evaluate_conversation_action_policy` can require `AWAIT_CONFIRMATION` before commit in a future phase.

## 6. Error, Storage & Retention Boundaries
- Environmental unavailability (timeout, rate limit, unsupported coverage, missing place/time, stale facts) maps to `partial_unavailable` / `insufficient_context` / `stale` — never a false save or fabricated safe-air result, and distinct from CRUD validation/authorization errors.
- Expiry (`expires_at`) is enforced on access, not only by cleanup jobs.
- Private activity text is minimized; public forecast facts are stored/cached separately from household/private context.

## 7. Decisions Resolved vs. Deferred
- **Resolved in 1C:** Contract shapes, CRUD preservation, eligibility boundaries, proposal/revision linkage, error/expiry semantics, and service ownership.
- **Deferred:**
  - **Phase 2 / 6B:** Active prompt/schema extension for same-call `ActivityContext` classification.
  - **Phase 3 / 6C:** Provider selection/feasibility, network adapter, forecast cache implementation, and TTL values.
  - **Phase 4 / 6D:** AQI convention, rule thresholds, health evidence, advice wording, and UI advice rendering.
