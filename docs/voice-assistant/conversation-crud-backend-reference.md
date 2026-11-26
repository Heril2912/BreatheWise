# BreatheWise Conversational CRUD & Query — Backend Reference

This document summarizes the complete backend pipeline for conversational activity **create, read/query, update, cancel, and permanent delete**, along with the exact files involved.

---

## 1. End-to-End Request Flow

1. **HTTP Entrypoint** (`backend/app/ai/router.py`):
   - `POST /api/v1/households/{household_id}/assistant/conversations/sessions/{session_id}/turns` -> `submit_finalized_conversation_turn`
   - Calls `execute_finalized_turn(...)` in `backend/app/ai/turn_orchestrator.py`.
2. **Turn Orchestration** (`backend/app/ai/turn_orchestrator.py`):
   - Loads `ConversationSession`, active `ActivityFocus`, and recent turns.
   - Resolves `tz_name = payload.timezone or conv.timezone or "UTC"`.
   - Retrieves candidate activities via `CandidateRetrievalService` (`backend/app/ai/candidate_retrieval.py`).
   - Calls `interpret_user_request(...)` or `reply_to_clarification(...)` in `backend/app/ai/router.py`.
3. **LLM Prompt & Interpretation** (`backend/app/ai/prompt.py`, `backend/app/ai/service.py`):
   - `INTERPRETATION_PROMPT_VERSION = "2026-11-25.v7"`
   - `INTERPRETATION_SCHEMA_VERSION = "2026-11-24.v4"`
   - `InterpretationService.interpret_text(...)` calls LM Studio, parses JSON into `RawProposeDecision`, `RawClarifyDecision`, `RawQueryDecision`, or `RawNoActionDecision`.
   - `RawQueryDecision.query_operation` (`RawProposedQueryActivities`) has:
     - `query_text: str | None` (max 500 chars)
     - `target_date: date | None`
     - `status: ActivityStatusEnum | None`
     - `unscheduled_only: bool`
     - `evidence: list[InterpretationEvidence]`
4. **Proposal Validation & Query Execution** (`backend/app/ai/proposal_validator.py`):
   - `ProposalValidationService.validate_and_build_preview(...)`
   - For `RawQueryDecision`, calls `_handle_query(...)`:
     - Builds `ActivityListQuery(status=..., from_date=..., to_date=..., q=query_op.query_text[:200], unscheduled_only=..., include_archived=..., limit=20, offset=0)`.
     - Calls `ActivityService.list_activities(...)`.
     - Returns `AssistantQueryResponse(matching_activities=..., total_matches=..., is_truncated=..., notice=...)`.
5. **Workflow Persistence & Execution** (`backend/app/ai/workflow_service.py`):
   - Creates `AssistantWorkflow` + `AssistantProposal` (or `AssistantClarification`).
   - `resolve_local_to_utc(dt, timezone)` converts naive local `scheduled_start` / `scheduled_end` to UTC using `timezone`.
   - Auto-applies (when `auto_apply=True`) via `ActivityService.create_activity`, `update_activity`, or `cancel_activity`.
6. **Authoritative Domain Service** (`backend/app/modules/planner/service.py`, `backend/app/modules/planner/router.py`, `backend/app/modules/planner/schemas.py`):
   - `ActivityService.create_activity`: resolves naive datetimes via `resolve_household_datetime(db, household_id, dt)`.
   - `ActivityService.list_activities`: filters by `household_id`, `purge_eligible_at`, `status`, `q` (`Activity.title.ilike(f"%{query.q.strip()}%")`), `unscheduled_only`, `subject_type`, `from_date` / `to_date` (converted to UTC bounds in `Household.timezone`), and `can_view_activity`.
   - `ActivityService.update_activity`: enforces `expected_version` optimistic locking, updates fields, increments `version`.
   - `ActivityService.permanent_delete_activities`: `POST /api/v1/households/{household_id}/activities/permanent-delete` — all-or-none batch delete with `expected_version` and `verify_subject_write_permission`.
7. **Spoken & Display Formatting** (`backend/app/ai/speech_formatter.py`):
   - `SpeechFormatter.format_query_response(...)` and `format_apply_outcome(...)`.

---

## 2. Known Failure Point for `"When is my morning walk scheduled?"` -> `"Found 0 matching activities."`

Even after fixing `from_date`/`to_date` clamping in `_handle_query`, if `query_op.query_text` contains a full phrase or extra words (e.g. `"morning walk scheduled"` or `"my morning walk"`) instead of `"Morning walk"`, `ActivityService.list_activities` runs:
```python
stmt = stmt.where(Activity.title.ilike(f"%{query.q.strip()}%"))
```
A substring `ILIKE '%morning walk scheduled%'` will **not** match `title = 'Morning walk'` and will return `0` rows.

---

## 3. Key Backend Files

- [router.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/router.py)
- [turn_orchestrator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/turn_orchestrator.py)
- [prompt.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/prompt.py)
- [service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/service.py)
- [schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/schemas.py)
- [proposal_validator.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/proposal_validator.py)
- [workflow_service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/workflow_service.py)
- [speech_formatter.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/speech_formatter.py)
- [planner/service.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/service.py)
- [planner/router.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/router.py)
- [planner/schemas.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/schemas.py)
