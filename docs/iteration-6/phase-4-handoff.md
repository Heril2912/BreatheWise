# BreatheWise Iteration 6 — Phase 4 Consolidated Handoff (4A + 4B + 4C)

## 1. Scope & Completion Status
- **Phase 4 (Master-Plan 6D — Backend advice before application):**
  - **4A:** Policy (`2026-11-28.us-epa.v1`), evidence registry (`epa-aqi-basics-2024`, `open-meteo-cams-2026`), and deterministic evaluator (`evaluate_environmental_advice`).
  - **4B:** Pre-application pipeline (`evaluate_proposal_environment`) and `action_policy.py` explicit-review hook (`require_environmental_review`).
  - **4C:** Acceptance-time revalidation (`revalidate_environmental_basis_for_acceptance`) and material-change detection (`has_material_environmental_change`).
- **Branch & HEAD:** `main` @ `56ed258` (`Ver 2.9.1 Frontend 2.0`).

## 2. Supported AQI Convention & Evidence Sources
- **Convention:** `US_EPA` (`us_aqi` from Open-Meteo Air Quality API).
- **Sources:**
  - `https://www.airnow.gov/aqi/aqi-basics/` (reviewed `2026-11-28`)
  - `https://open-meteo.com/en/docs/air-quality-api` (reviewed `2026-11-28`)

## 3. Architecture & Callable Interfaces
- [backend/app/ai/environmental_evaluator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/environmental_evaluator.py): `classify_us_aqi`, `evaluate_environmental_advice`, `EVIDENCE_REGISTRY`.
- [backend/app/ai/environmental_pipeline.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/environmental_pipeline.py): `evaluate_proposal_environment`, `has_material_environmental_change`, `revalidate_environmental_basis_for_acceptance`.
- [backend/app/ai/action_policy.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/action_policy.py): `evaluate_conversation_action_policy(..., require_environmental_review=...)`.
- **Freshness & Material-Change Rules:** Unexpired evaluations (`valid_until > accepted_at`) are reused without a provider call; expired evaluations refresh outside mutation transactions and trigger `REQUIRE_RE_REVIEW` only on semantic changes (`policy_version`, `aqi_convention`, `requires_explicit_review`, `advice_severity`, `status`).

## 4. Files Changed Across Phase 4
- [backend/app/ai/environmental_evaluator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/environmental_evaluator.py)
- [backend/app/ai/environmental_pipeline.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/environmental_pipeline.py)
- [backend/app/ai/action_policy.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/action_policy.py)
- [backend/tests/test_environmental_evaluator_4a.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_environmental_evaluator_4a.py)
- [backend/tests/test_environmental_pipeline_4b.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_environmental_pipeline_4b.py)
- [backend/tests/test_environmental_acceptance_4c.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_environmental_acceptance_4c.py)
- [docs/iteration-6/phase-4-handoff.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-4-handoff.md)

## 5. Verification Results & Remaining Blockers
- **Deterministic Tests:** `test_environmental_acceptance_4c.py`, `test_environmental_pipeline_4b.py`, `test_environmental_evaluator_4a.py`, `test_typed_loop_end_to_end.py` → all passed.
- **Live PostgreSQL / Provider / Browser:** Blocked in sandbox (PostgreSQL, LM Studio, and outbound network unavailable).

## 6. Phase 5 Entry State
- Phase 4 backend evaluation, pre-application gating, and acceptance-time revalidation are ready for Phase 5 UI/advice presentation and richer alternatives.
