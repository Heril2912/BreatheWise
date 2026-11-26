# BreatheWise Phase 8B Handoff: Four-Family CRUD Contracts & Integration

## 1. Final Four-Family Mapping
- **CREATE (`crud_family="create"`)**: `create_activity` (`RawProposedCreateActivity`)
- **READ (`crud_family="read"`)**: `query_activities` (`RawProposedQueryActivities`, `query_text` max_length=200 aligned with planner `q`)
- **UPDATE (`crud_family="update"`)**: `update_activity`, `complete_activity`, `reopen_activity`, `report_progress`, `correct_progress`
- **DELETE (`crud_family="delete"`)**: `cancel_activity` (`RawProposedCancelActivity` — preserves records/history via cancellation)
- **Non-CRUD Outcomes**: `RawClarifyDecision` (`clarify`) and `RawNoActionDecision` (`no_action`) require no mutation.

## 2. End-to-End Integration Path
`Typed input or Moonshine transcript → POST /api/v1/households/{household_id}/assistant/turns → InterpretationService (single LLM structured-output call + normalization) → ProposalValidator (DB/version/household checks) → ActivityService (create/read/update/cancel) → Authoritative Turn Response`

## 3. Changed Files & Contract Versions
- `backend/app/ai/schemas.py`: Added `CrudFamilyEnum`, enforced `Literal[CrudFamilyEnum.*]` on all `RawProposed*` models, added `RawProposedCancelActivity`, aligned `RawProposedQueryActivities.query_text` to `max_length=200`, bumped `INTERPRETATION_SCHEMA_VERSION = "2026-11-26.v5"`.
- `backend/app/ai/prompt.py`: Bumped `INTERPRETATION_PROMPT_VERSION = "2026-11-26.v8"`.
- `backend/tests/test_crud_contracts_8b1.py`: Parametrized validation tests for all four CRUD families, mismatched family/operation rejection, unknown-field rejection, contradictory update fields, non-CRUD decisions, and `query_text` 200-char limit.

## 4. Verification Results & Pending Checks
- **Executed**:
  - `backend/.venv/bin/pytest backend/tests/test_crud_contracts_8b1.py backend/tests/test_voice_transcription.py -q`: **18 passed** (13 in `test_crud_contracts_8b1.py`, 5 in `test_voice_transcription.py`).
- **Pending Live Verification**:
  - Live LM Studio + PostgreSQL typed walkthrough (`create → read → update → read → cancel → read`) and live Moonshine microphone acceptance (PostgreSQL/LM Studio not reachable from this sandbox).

## 5. Entry Requirements for Phase 8C
- Start PostgreSQL, LM Studio, `./tools/bw-stt`, and `bw-tts` in terminals and run the live typed + voice walkthrough.
