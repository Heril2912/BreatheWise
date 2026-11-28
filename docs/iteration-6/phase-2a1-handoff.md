# BreatheWise Iteration 6 — Phase 2a.1 Handoff

## 1. Repository State
- **Branch:** `main`
- **HEAD Commit:** `56ed258` (`Ver 2.9.1 Frontend 2.0`)
- **Inspected 1C Documents:** [phase-1c-environmental-contracts.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-1c-environmental-contracts.md), [phase-1c-handoff.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-1c-handoff.md).

## 2. Prompt & Schema Versions
- **Prompt Version:** `2026-11-27.v10` → `2026-11-28.v11` ([backend/app/ai/prompt.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/prompt.py#L15))
- **Schema Version:** `2026-11-27.v6` → `2026-11-28.v7` ([backend/app/ai/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py#L28))
- **Model Alias:** `LMSTUDIO_MODEL = "qwen/qwen3-4b-2507"` ([backend/app/core/config.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/core/config.py#L43))

## 3. Provider Wire Fields & Internal Mapping
- **Flat Provider Fields on `RawProposeDecision`:**
  - `activity_setting`: `"outdoor" | "indoor" | "unknown" | None`
  - `activity_category`: `str | None`
  - `activity_setting_evidence`: `str | None`
- **Internal Contract:** `ActivityContext` (`ActivitySettingEnum`, `ActivityCategoryEnum`, `evidence: list[str]`, `qualifiers: dict[str, bool | str]`) mapped via `extract_activity_context(raw)` in [backend/app/ai/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py).
- **Compatibility & Invalid Context:** Missing or invalid optional `activity_category` / `activity_setting` values coerce to `unknown` without failing a valid CRUD command.

## 4. Files Changed
- [backend/app/ai/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py)
- [backend/app/ai/prompt.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/prompt.py)
- [backend/tests/test_activity_context_2a1.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_activity_context_2a1.py)
- [docs/iteration-6/phase-2a1-handoff.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-2a1-handoff.md)

## 5. Verification Results
- **Deterministic Tests:** `test_activity_context_2a1.py`, `test_crud_contracts_8b1.py`, `test_typed_loop_end_to_end.py`, `test_proposal_apply.py` → all passed.
- **Live Model / Browser:** Blocked — LM Studio (`127.0.0.1:1234`), PostgreSQL (`127.0.0.1:5432`), and backend (`127.0.0.1:8000`) were not running.

## 6. Hooks & Unresolved Work for Phase 2a.2
- **Clarification & Revision Continuity:** Preserve `ActivityContext` across scheduling clarification turns and invalidate/re-extract when explicit setting changes occur (`"Make it indoors"`).
- **Proposal Revision Binding:** Bind `ActivityContext` to `AssistantProposal` / `workflow_revision` without leaking into `proposed_changes`.
- **Deterministic Create Eligibility:** Evaluate `create_activity` + `setting == "outdoor"` in a dedicated backend eligibility helper.
- **Direct Workflow Paths:** `turn_orchestrator.py` direct confirmation/rejection (`_CONFIRM_RE`, `_REJECT_RE`) continues to bypass LLM interpretation.
