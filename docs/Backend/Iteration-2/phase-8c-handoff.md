# BreatheWise Phase 8C Handoff: Context Snapshot, Target Resolution & Duplicate Handling

## 1. Final Context Structure & Retrieval Limits
- `CandidateActivitySummary` (`backend/app/ai/schemas.py`): `id`, `version`, `title`, `status`, `schedule_type` (`exact_time` | `date_only` | `unscheduled`), `scheduled_date`, `scheduled_start`, `scheduled_end`, `duration_minutes`, `location`, `subject_type`.
- `RetrievalScopeSummary` (`backend/app/ai/schemas.py`): `subject_scope`, `date_window`, `result_limit` (default `10`, max `50`), `total_matched`, `truncated`.
- `InterpretationContextEnvelope.retrieval_scope`: Optional `RetrievalScopeSummary` conveying bounded retrieval coverage to the single-call interpretation prompt.

## 2. Target-Resolution & Clarification Rules
- `CandidateRetrievalService.retrieve_permitted_candidates` (`backend/app/ai/candidate_retrieval.py`) populates `version` on each `CandidateActivitySummary` from the authoritative DB row.
- Existing `ProposalValidator` and `WorkflowService` enforce permitted candidate IDs, focus/clarification binding, and apply-time version/household checks.

## 3. Possible-Duplicate Behavior & Limits
- `CandidateRetrievalService.find_possible_duplicates` identifies plausible active duplicates among permitted candidates (matching `subject_type`, normalized `title`, and target date), excluding `completed` and `cancelled` records and never silently merging or mutating.

## 4. Changed Files & Contract Versions
- `backend/app/ai/schemas.py`: `INTERPRETATION_SCHEMA_VERSION = "2026-11-26.v5"`.
- `backend/app/ai/prompt.py`: `INTERPRETATION_PROMPT_VERSION = "2026-11-26.v8"`.
- `backend/app/ai/candidate_retrieval.py`: Populated `version` on `CandidateActivitySummary`; added `find_possible_duplicates`.
- `backend/tests/test_context_snapshot_8c1.py` & `backend/tests/test_target_and_duplicates_8c2.py`.

## 5. Verification Results & Pending Checks
- **Executed**:
  - `backend/.venv/bin/pytest backend/tests/test_target_and_duplicates_8c2.py backend/tests/test_context_snapshot_8c1.py backend/tests/test_crud_contracts_8b1.py backend/tests/test_voice_transcription.py -q`: **23 passed** in 0.09s.
- **Pending Live Verification**:
  - Live PostgreSQL + LM Studio walkthrough (`create → possible duplicate clarification → intentional repeat → ambiguous update → clarification selection → read`).

## 6. Entry Requirements for Phase 8D
- Start PostgreSQL, LM Studio, `./tools/bw-stt`, and `bw-tts` in terminals to exercise live end-to-end voice/typed flows.
