# BreatheWise Phase 8D Handoff: Deterministic Transactional Conversational CRUD

## 1. Execution Flow & Transaction Boundaries
- **Turns & Apply Path**:
  `POST /api/v1/households/{household_id}/assistant/turns` (`backend/app/ai/turn_orchestrator.py:execute_finalized_turn`) → `InterpretationService` → `ProposalValidator` → `WorkflowService.apply_proposal` → `ActivityService` (`backend/app/modules/planner/service.py`).
- **Transaction Ownership**:
  `ActivityService` uses `db.flush()` with zero `db.commit()` calls, so `router.py` / `turn_orchestrator.py` owns the single atomic database transaction covering the activity mutation, domain event, and applied-proposal state.

## 2. Verification Results
- **Executed (Deterministic)**:
  - `backend/.venv/bin/pytest backend/tests/test_transactional_crud_8d.py backend/tests/test_target_and_duplicates_8c2.py backend/tests/test_context_snapshot_8c1.py backend/tests/test_crud_contracts_8b1.py backend/tests/test_voice_transcription.py -q`: **25 passed** in 0.09s.
- **Pending Live Verification** (PostgreSQL `127.0.0.1:5432` and LM Studio are not reachable from this sandbox):
  - Live typed walkthrough: `create → read → update → read → cancel → read`, idempotency replay, stale-version conflict, and possible-duplicate clarification.

## 3. Startup Commands for Manual Live Verification
- **Backend**: `cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000`
- **Frontend**: `cd frontend && npm run dev`
- **STT (Moonshine)**: `./tools/bw-stt`
- **TTS (Kokoro)**: `bw-tts`

## 4. Readiness for Phase 8E
- Phase 8D deterministic checks pass; live PostgreSQL + LM Studio walkthrough remains pending before declaring full live acceptance.
