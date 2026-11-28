# BreatheWise Iteration 6 — Phase 1A Handoff

## 1. Repository State
- **Branch:** `main`
- **HEAD Commit:** `56ed258` (`Ver 2.9.1 Frontend 2.0`)
- **Uncommitted Changes:** None prior to this handoff.
- **Files Changed in Phase 1A:** None (all four reported CRUD symptoms were already resolved in the current codebase; deterministic checks verified the behavior).

## 2. Prompt, Schema, and Model Configuration
- **Prompt Version:** `INTERPRETATION_PROMPT_VERSION = "2026-11-27.v10"` ([backend/app/ai/prompt.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/prompt.py#L15))
- **Schema Version:** `INTERPRETATION_SCHEMA_VERSION = "2026-11-27.v6"` ([backend/app/ai/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py#L28))
- **Configured Model Alias:** `LMSTUDIO_MODEL = "qwen/qwen3-4b-2507"` ([backend/app/core/config.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/core/config.py#L43))

## 3. Active Request-Path Ownership Map
1. **User Turn & Conversation State:**
   - Frontend: [TypedAssistantSection.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/TypedAssistantSection.tsx), [AssistantPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/assistant/AssistantPage.tsx), [assistant.ts](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/api/assistant.ts)
   - Backend API: [router.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/router.py) (`interpret_user_request`, `apply_proposal`)
2. **Pending Conversation State & Confirmation Dispatch:**
   - [turn_orchestrator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/turn_orchestrator.py#L279-L360) checks `conv.active_workflow_id` and `AssistantWorkflowState.PENDING_PROPOSAL`, routing direct confirmations (`_CONFIRM_RE`) to `WorkflowService.apply_proposal`, rejections (`_REJECT_RE`) to `WorkflowService.reject_proposal`, and uncertain confirmations (`_UNCERTAIN_CONFIRM_RE`) to clarification.
3. **Provider Adaptation & Validation:**
   - [adapter.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/adapter.py), [service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/service.py), [proposal_validator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/proposal_validator.py)
4. **Proposal Construction & Authorized Application:**
   - [workflow_service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/workflow_service.py) (`apply_proposal` at line 578) and [planner/service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/service.py)
5. **Frontend Schedule Formatting & Refresh:**
   - [ActivitiesPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/ActivitiesPage.tsx#L42-L58), [TodayScheduleCard.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/household/TodayScheduleCard.tsx#L147-L152), [ConversationPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/voice/ConversationPage.tsx#L234-L238)

## 4. Reported Symptoms & Current Status
| Reported Symptom | Current Status | Owning Boundary | Evidence |
| --- | --- | --- | --- |
| 1. Approving a pending proposal produces another create proposal instead of applying it | **Not reproduced (already fixed)** | `turn_orchestrator.py` lines 282-345 | Deterministic tests in `test_typed_loop_end_to_end.py` and `test_proposal_apply.py` pass |
| 2. Explicit time (e.g., 8 a.m.) appears as "All day" after saving | **Not reproduced (already fixed)** | `proposal_validator.py`, `workflow_service.py`, `ActivitiesPage.tsx` | `scheduled_start` is propagated and formatted with `Intl.DateTimeFormat`; `"All day"` only renders when `scheduled_start` is null and `scheduled_date` is set |
| 3. Successful update is followed by an empty activity query | **Not reproduced (already fixed)** | `turn_orchestrator.py`, `planner/service.py` | Deterministic tests in `test_crud_semantics_and_guards.py` and `test_yoga_update_regression.py` pass |
| 4. Moving an activity to another date/time fails or changes wrong values | **Not reproduced (already fixed)** | `proposal_validator.py` lines 450-505 | `proposed_changes` updates `scheduled_start`/`scheduled_date` cleanly while preserving unrelated fields; deterministic tests pass |

## 5. Verification Results
- **Deterministic Backend Tests (Targeted CRUD & Typed Loop):**
  - `backend/.venv/bin/pytest backend/tests/test_typed_loop_end_to_end.py backend/tests/test_proposal_apply.py backend/tests/test_conversational_consent_and_dates.py backend/tests/test_transactional_crud_8d.py backend/tests/test_crud_semantics_and_guards.py -q` → **46 passed**.
  - `backend/.venv/bin/pytest tests/test_crud_contracts_8b1.py -q` (from `backend/`) → **13 passed**.
  - `backend/.venv/bin/pytest tests/test_yoga_update_regression.py -q` (from `backend/`) → **2 passed**.
- **Deterministic Backend Tests (Full Suite, excluding live LM Studio evals):**
  - `backend/.venv/bin/pytest backend/tests/ -q --ignore=backend/tests/eval_phase3a2_lmstudio.py --ignore=backend/tests/eval_phase3b2_lmstudio.py --ignore=backend/tests/eval_phase3c2_lmstudio.py --ignore=backend/tests/smoke_lmstudio.py` → **238 passed, 3 failed** (the 3 failures require a live PostgreSQL instance on `127.0.0.1:5432`, which is not running/accessible in the sandbox).
- **Frontend Build:**
  - `cd frontend && npm run build -- --mode development` → **Passed** (`dist/` built in 118ms).
- **Live API & Browser Verification:**
  - **Blocked:** Local backend (`http://127.0.0.1:8000/health`), LM Studio (`http://127.0.0.1:1234/v1/models`), and PostgreSQL (`127.0.0.1:5432`) were not running.

## 6. Remaining Blockers & Phase 1B Entry State
- **Blockers:** Live end-to-end verification with PostgreSQL + LM Studio (`tools/verify_live_crud.py`) and browser UI verification remain to be run when local services are started.
- **Phase 1B Entry State:** The conversational CRUD foundation is verified deterministically and ready for Phase 1B (Assistant interface foundation).
