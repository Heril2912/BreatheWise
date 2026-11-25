# Phase 7C Handoff: Authoritative Conversational Activity Queries & Grounded Spoken Answers (7C.1 – 7C.2)

## 1. Consolidated Scope (7C.1 – 7C.2)
- **7C.1 (Authoritative Query Retrieval)**:
  - Added `unscheduled_only` to `RawProposedQueryActivities` (`schemas.py`) and `prompt.py` JSON schema.
  - Updated `ProposalValidator` (`backend/app/ai/proposal_validator.py`) to forward `q`, `unscheduled_only`, and `include_archived` (for `completed` status) to `ActivityService.list_activities`.
- **7C.2 (Grounded Spoken & Visual Query Answers)**:
  - Verified `SpeechFormatter.format_query` (`backend/app/ai/speech_formatter.py`) formats 0, 1, and multi-match results with `format_speakable_time` / `format_speakable_date` and `total_matches` without inventing counts or times.
  - Enhanced `ConversationPage.tsx` `renderTaskSummary` for `query_result` to show `total_matches`, `is_truncated` indicator, schedule (`scheduled_start`, `scheduled_date`, or `Not scheduled`), and non-default status.

## 2. Checks Executed & Observed Results
- Backend: `cd backend && .venv/bin/pytest tests/test_activities_http.py tests/test_phase6a2_finalized_turns.py tests/test_speech_formatter.py -q` → `22 passed, 1 warning in 3.49s`.
- Frontend: `cd frontend && npm run build` (`tsc -b && vite build`) → succeeded; `npm run lint` (`oxlint src`) → `0 errors`.
- Live browser + LM Studio + Kokoro spoken-query walkthrough remains pending.

## 3. Phase 7D Entry Requirements
- Authoritative query retrieval, grounded speech formatting, and query summary cards are complete and build/lint clean; **Phase 7D** (dedicated conversation-experience improvements) can now proceed.
