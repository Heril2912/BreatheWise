# BreatheWise Iteration 6 — Phase 2B Handoff

## 1. Naming Correction
- The previous handoff (`docs/iteration-6/phase-2a1-handoff.md`) corresponds to **Phase 2A** (originally planned as `2a.1`).
- This task is **Phase 2B** (originally planned as `2a.2`).

## 2. Repository State
- **Branch:** `main`
- **HEAD Commit:** `56ed258` (`Ver 2.9.1 Frontend 2.0`)
- **Inspected Configuration:**
  - Prompt: `2026-11-28.v11` ([backend/app/ai/prompt.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/prompt.py#L15))
  - Schema: `2026-11-28.v7` ([backend/app/ai/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py#L28))
  - Model Alias: `qwen/qwen3-4b-2507` ([backend/app/core/config.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/core/config.py#L43))

## 3. Context Continuity, Proposal Binding & Eligibility
- **Module Added:** [backend/app/ai/environmental_eligibility.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/environmental_eligibility.py)
  - `resolve_effective_activity_context(...)`: Preserves `prior_context` only when `is_same_draft=True`, `activity_replaced=False`, and `current_context.setting == ActivitySettingEnum.UNKNOWN`. Explicit `outdoor`/`indoor` replaces prior context; unrelated or replaced activities never inherit prior context.
  - `evaluate_environmental_eligibility(...)`: Returns `EnvironmentalEligibilityResult(eligible, reason, setting)`. Eligible only for `operation == "create_activity"`, `is_ready_for_proposal=True`, active/pending workflow state, and `setting == ActivitySettingEnum.OUTDOOR`.
- **Future Pre-Apply Hook:** In `WorkflowService` / `turn_orchestrator.py` before `WorkflowService.apply_proposal` (keeping provider I/O outside the short mutation transaction).

## 4. Files Changed
- [backend/app/ai/environmental_eligibility.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/environmental_eligibility.py)
- [backend/tests/test_environmental_eligibility_2b.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_environmental_eligibility_2b.py)
- [docs/iteration-6/phase-2b-handoff.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-2b-handoff.md)

## 5. Verification Results
- **Deterministic Tests:** `test_environmental_eligibility_2b.py`, `test_activity_context_2a1.py`, `test_crud_contracts_8b1.py`, `test_typed_loop_end_to_end.py`, `test_proposal_apply.py` → all passed.
- **Live Model / API / Browser:** Blocked — LM Studio (`127.0.0.1:1234`), PostgreSQL (`127.0.0.1:5432`), and backend (`127.0.0.1:8000`) were not running.

## 6. Phase 3 / Master-Plan 6C Entry Requirements
- Forecast provider feasibility, location resolution (`ResolvedPlaceTime`), normalized `ForecastFact` adapters, shared caching, freshness, and coverage belong to Phase 3 / 6C.
