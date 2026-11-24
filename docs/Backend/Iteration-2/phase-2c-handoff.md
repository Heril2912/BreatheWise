# BreatheWise Voice Phase 2C Handoff
## Complete Typed Loop: Workflow Persistence, Proposal Application, & Minimal Testing UI

**Date**: 2026-11-24 (Asia/Kolkata)  
**Status**: Completed and Verified (Phase 2C Complete; full Voice Phase 2 typed loop achieved)  
**Milestone**: Voice Phase 2C (2C.1 Persisted Proposals & Clarifications, 2C.2 Reviewed Apply & Recovery, 2C.3 Minimal Testing Interface & Complete Typed Loop Verification)  
**Branch**: `backend-ai`  

---

### 1. Checkpoint Scope and Delivered Capabilities

Phase 2C completes the interactive, human-in-the-loop typed assistant workflow. It connects natural-language interpretation to audited, transactional mutations in the underlying activity domain with optimistic concurrency and network failure recovery:

1. **Workflow & Proposal Persistence (`backend/app/ai/models.py`, `backend/app/ai/workflow_service.py`)**:
   - `assistant_workflows`: Stores multi-turn context (`initial_text`, `reference_timestamp`, `timezone`, optimistic `revision`, status `pending_proposal`, `pending_clarification`, `applied`, `rejected`, `expired`, `superseded`).
   - `assistant_proposals`: Persists backend-validated candidate modifications, immutable `before_state`, optimistic `target_version`, `clear_fields`, `applied_activity_id`, `applied_at`, and expiration timestamps (`expires_at`).
   - `assistant_clarifications`: Persists targeted clarifying questions, candidate references, and reply texts across bounded turns (`turn_number <= 3`).
   - Strict scoping: All workflows, proposals, and clarifications are strictly bounded to `household_id` and the creator's `actor_user_id`.

2. **Clarification Reply Handling (`POST /assistant/clarifications/reply`)**:
   - Accepts user answers while preserving original reference timestamps and household timezones.
   - Evaluates multi-turn context against permitted activity candidates.
   - Transitions to an actionable proposal preview once ambiguity is resolved or returns bounded follow-up questions up to `ASSISTANT_MAX_CLARIFICATION_TURNS`.

3. **Explicit Review & Application (`POST /assistant/proposals/{proposal_id}/apply`)**:
   - Requires explicit human review before committing mutations to the database.
   - Re-evaluates permissions, active household membership, and subject write rules at apply-time.
   - Re-checks optimistic concurrency: rejects stale workflow revisions (`revision != expected_revision`) and concurrent target activity updates (`target_act.version != prop.target_version`) with HTTP 409 Conflict.
   - Executes atomic activity creation/update, emits domain events (`activity_created`, `activity_updated`), and marks proposal/workflow as `applied` in a single transaction.

4. **Idempotent Acceptance & Lost-Response Recovery**:
   - Re-invoking `/apply` on an already applied proposal safely replays the prior committed outcome (`is_replayed=True`, returning the existing `activity_id`) without duplicate activities, database rows, or event emissions.
   - Guarded against apply timeouts: network dropped responses can be safely retried without fear of creating duplicate records.

5. **Explicit Rejection (`POST /assistant/proposals/{proposal_id}/reject`)**:
   - Rejects and discards draft proposals cleanly.
   - Guarantees zero activity mutations or domain events.

6. **Minimal Testing Interface (`frontend/src/features/planner/TypedAssistantSection.tsx`)**:
   - Embedded cleanly into the authenticated household view (`AdminDashboardPage` and `MemberDashboardPage`).
   - Natural language input form with submit and cancellation controls.
   - Explicit proposal review card displaying exact interpreted schedule, timezone, and field diffs (new values and cleared fields).
   - Dedicated "Save Proposal" and "Reject & Discard" buttons bound to the reviewed proposal ID and revision.
   - Lost apply response recovery button ("Retry Save (Recover)").
   - Interactive clarification turn replies with one-click candidate selections.
   - Read-only query results representation.
   - Saved activities drawer allowing instant inspection of household activities across page reloads.
   - Fallback manual activity create form when LM Studio is offline or unavailable.
   - Immediate context clearing on household or account switch.

---

### 2. Changed & Added Files

#### Backend
- `backend/app/ai/models.py`: Database models for workflows, proposals, and clarifications.
- `backend/app/ai/workflow_service.py`: Service managing persistence, clarification replies, apply/reject atomicity, and expiry.
- `backend/app/ai/schemas.py`: Schemas for proposal preview, apply/reject payloads, responses, and query results.
- `backend/app/ai/router.py`: Registered endpoints for `/workflows/{id}`, `/clarifications/reply`, `/proposals/{id}/apply`, `/proposals/{id}/reject`.
- `backend/alembic/versions/536a8f06e9ed_create_assistant_workflow_and_proposal_.py`: Migration creating tables.
- `backend/alembic/versions/089c41542cdf_add_applied_activity_fields_to_proposals.py`: Migration adding applied activity fields.
- `backend/tests/test_workflow_persistence.py`: 6 tests for workflow lifecycle, multi-turn clarifications, and supersession.
- `backend/tests/test_proposal_apply.py`: 11 tests for apply/reject atomicity, idempotency, stale versions, and permission revocation.
- `backend/tests/test_typed_loop_end_to_end.py`: 8 end-to-end loop tests covering complete user journeys.

#### Frontend
- `frontend/src/api/assistant.ts`: TypeScript contracts and API client methods for assistant endpoints and activity CRUD with 30s timeout and AbortSignal support.
- `frontend/src/features/planner/TypedAssistantSection.tsx`: Complete typed testing interface component.
- `frontend/src/features/planner/TypedAssistantSection.css`: Responsive, accessible styles matching BreatheWise tokens.
- `frontend/src/features/household/AdminDashboardPage.tsx`: Integrated assistant section into administrator dashboard.
- `frontend/src/features/household/MemberDashboardPage.tsx`: Integrated assistant section into member dashboard.

---

### 3. Verification & Checks Executed

1. **Full Backend Test Regression**:
   - `pytest backend/tests/ -q`: **107 passed, 0 failed** in 15.58s across all modules (auth, activities, households, invitations, child profiles, and assistant workflows).
2. **Frontend Linter**:
   - `npm run lint` (`oxlint src`): **0 errors, 0 warnings** across 25 source files.
3. **Frontend Production Build**:
   - `npm run build` (`tsc -b && vite build`): Succeeded cleanly with zero TypeScript errors. Output built into `dist/`.
4. **End-to-End Typed Loop Scenarios Verified**:
   - [x] Create request &rarr; preview review &rarr; apply &rarr; retrieve saved activity.
   - [x] Edit one field &rarr; review before/after diff &rarr; save &rarr; untouched fields preserved.
   - [x] Optional field clearing (`clear_fields`).
   - [x] Clarification turn loop &rarr; answer reply &rarr; correct proposal &rarr; save.
   - [x] Explicit rejection &rarr; zero activities or events created.
   - [x] Read-only query execution &rarr; grounded matches returned without mutations.
   - [x] Tentative/negated input &rarr; honest no-action outcome &rarr; zero mutations.
   - [x] Duplicate save &rarr; idempotent recovery without duplicate rows.
   - [x] Optimistic revision conflict & target version conflict &rarr; HTTP 409 Conflict.
   - [x] Expired proposal apply &rarr; HTTP 409 Conflict.
   - [x] Cross-household access / unauthorized actor &rarr; HTTP 404/403.
   - [x] Provider failure &rarr; preserved input and working manual fallback.

---

### 4. Configuration & Startup Instructions

#### Backend
```bash
cd backend
source .venv/bin/activate
# Run migrations
alembic upgrade head
# Start FastAPI server
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

#### Frontend
```bash
cd frontend
npm run dev
# Opens at http://localhost:5173
```

#### LM Studio Setup (Optional for live provider interpretation)
- URL: `http://127.0.0.1:1234/v1`
- Model: `qwen/qwen3-4b-2507`
- Set in `backend/.env`:
  ```bash
  LMSTUDIO_ENABLED=true
  LMSTUDIO_BASE_URL=http://127.0.0.1:1234/v1
  LMSTUDIO_MODEL=qwen/qwen3-4b-2507
  LMSTUDIO_API_KEY=<your_token>
  ```
- Smoke check script:
  ```bash
  PYTHONPATH=backend python3 backend/tests/smoke_lmstudio.py
  ```

---

### 5. Manual Test Sequence for Users

1. Open `http://localhost:5173/login` and log into your household.
2. In the dashboard, locate the **Typed Assistant (Phase 2C)** card.
3. **Test Create**: Enter *"Schedule evening breathing at 7pm in Balcony"* and press Enter. Review the generated proposal card with exact schedule and location. Click **Save Proposal**. A green confirmation appears with the committed Activity ID.
4. **Inspect Activities**: Click **Inspect Activities** in the top-right of the card to see the newly saved activity listed with its version (`v1`).
5. **Test Update**: Type *"Move evening breathing to 8pm"*. Review the diff table showing `19:00:00 -> 20:00:00`. Click **Save Proposal**. Notice the version updates to `v2` in the activity list.
6. **Test Rejection**: Type *"Schedule swimming tomorrow"*. When the proposal preview appears, click **Reject & Discard**. Notice zero activities are added.
7. **Test Clarification**: Type *"Schedule yoga"* without a date. The assistant displays a clarifying question with candidate options. Click an option or type a date to resolve it to a proposal.
8. **Test Offline Fallback**: If LM Studio is not running, click **Manual Create** to enter and save activities directly via the authoritative manual activity API.

---

### 6. Scope Boundaries & Readiness for Phase 3

- **Phase 2 Status**: The complete typed voice-domain loop is **100% complete and verified**.
- **Voice / Speech**: Speech-to-text (Whisper), text-to-speech (Kokoro), and continuous audio conversation remain deferred to subsequent speech phases.
- **Rich Memory & Progress**: Cross-session user preferences, longitudinal asthma/air analytics, and progress tracking belong to Phase 3.
