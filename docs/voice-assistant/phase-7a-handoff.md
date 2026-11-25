# Phase 7A Handoff: Authoritative Activity APIs & Conversational Operation Integration (7A.1 – 7A.2)

## 1. Consolidated Scope (7A.1 – 7A.2)
- **7A.1 (Authoritative Activity APIs)**:
  - Reused `ActivityService` (`backend/app/modules/planner/service.py`) and `/api/v1/households/{household_id}/activities` (`router.py`) for list, detail, manual create, partial update (`PATCH` with `expected_version`), and cancellation (`POST /{activity_id}/cancel`).
  - Extended `ActivityListQuery`, `list_activities` (`router.py`), and `ActivityService.list_activities` with bounded title search (`q`, max 200 chars, SQL `ilike`) and `unscheduled_only` (`scheduled_date IS NULL AND scheduled_start IS NULL`).
- **7A.2 (Conversational Operation Integration)**:
  - Added `elif "cancel" in op_name: text = f"Cancelled {title}."` in `SpeechFormatter.format_apply_outcome` (`backend/app/ai/speech_formatter.py`) so cancelled activities are never reported as `"Proposal applied and saved"`.
  - Updated `prompt.py` so general schedule-list queries leave `query_text: null` (never `"my schedule"`) and `evidence` quotes are verbatim substrings of user input (or `[]` for queries).

## 2. Status, Schedule & Removal Semantics
- **Schedule**: Distinguishes unscheduled (`scheduled_date=None, scheduled_start=None`), date-only (`scheduled_date` set, `scheduled_start=None`), and exact-time (`scheduled_start` set).
- **Removal**: Uses domain cancellation (`status="cancelled"`) without physical or cascade deletion.

## 3. Checks Executed & Observed Results
- `cd backend && .venv/bin/pytest tests/test_activities_http.py tests/test_phase6a1_conversation_sessions.py tests/test_phase6a2_finalized_turns.py tests/test_speech_formatter.py -q` → `41 passed, 1 warning in 3.04s` (database-backed HTTP API tests + mocked-LLM turn tests + speech formatter unit tests).
- Live LM Studio text-only walkthrough (`create -> update -> query -> cancel -> query`) remains pending.

## 4. Phase 7B Entry Requirements
- Authoritative activity list/detail/create/update/cancel APIs (`q`, `unscheduled_only`, `status`, `from_date`, `to_date`, `limit`, `offset`) and grounded conversational operation/cancellation formatting are ready for the **Phase 7B** Activities management frontend.
