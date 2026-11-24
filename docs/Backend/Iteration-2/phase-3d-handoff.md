# BreatheWise Iteration 2 — Phase 3D Handoff & Phase 3 Overall Assessment

**Document Version:** 1.0  
**Date:** 2026-11-24  
**Working Branch:** `backend-ai`  
**Checkpoint:** Phase 3D.2 — Archive interface, cleanup execution, and Phase 3 completion assessment  

---

## 1. Implemented Outcome & Deliverables

Phase 3D delivers retention enforcement, archive inspection, safe reopening, background cleanup, and overall Phase 3 closure.

### Key Capabilities Delivered

1. **Explicit Retention Invariants**:
   - Active (`planned`, `in_progress`) and `cancelled` activities are retained without purge deadlines (`purge_eligible_at = None`).
   - `completed` activities establish `completed_at` and `purge_eligible_at = completed_at + 30 days`.
   - Idempotent re-completion preserves original timestamps and deadlines without extending or resetting retention.
   - Reopening before the 30-day deadline (`now < purge_eligible_at`) clears `completed_at` and `purge_eligible_at`, restoring active visibility while preserving progress report history.
   - Reopening at or after the deadline (`now >= purge_eligible_at`) is strictly rejected with `HTTP 409 Conflict`.
2. **Immediate Logical Expiry Exclusion**:
   - Records with `purge_eligible_at <= now` are immediately excluded from all ordinary reads (`GET /activities`, `GET /activities/{id}`, progress history) and AI candidate retrieval, ensuring privacy even before physical deletion runs.
3. **Archive Interface & Reopen**:
   - Testing UI (`TypedAssistantSection.tsx`) extended with an **Active** vs. **Archive (30d)** toggle.
   - Shows completed activities with completion timestamp and retention expiry date in the household timezone.
   - Includes educational disclaimer explaining the 30-day completed activity retention policy.
   - One-click **Reopen** button triggers existing supported lifecycle API (`POST /activities/{id}/reopen`) with optimistic versioning and error handling.
4. **Lifespan Background Cleanup Worker**:
   - FastAPI `lifespan` launches an async background task offloaded to worker threads via `asyncio.to_thread`.
   - Non-blocking startup catch-up run.
   - Periodic execution (`RETENTION_CLEANUP_INTERVAL_SECONDS=3600`, default 1 hour).
   - Process-level `asyncio.Lock` prevents overlapping runs.
   - Database-level `with_for_update(skip_locked=True)` prevents collisions between concurrent server processes or CLI invocations.
   - Clean task cancellation on shutdown without leaking sessions or leaving dirty transactions.
5. **Physical Cleanup & Replay Protection**:
   - `RetentionCleanupService` purges expired activities and child records (progress reports, activity events, activity focuses).
   - Sanitizes assistant proposals (`{"purged": true}`) and clears candidate activity ID arrays in clarifications.
   - Prunes conversation turns mentioning purged titles or UUIDs.
   - Idempotency records have `activity_id` set to `None`, ensuring replays return `HTTP 410 Gone` and never resurrect purged records.

---

## 2. Retention Category Matrix

| Category | Status & Invariant | Query Visibility | Reopen Eligibility | Purge Action |
| :--- | :--- | :--- | :--- | :--- |
| **Active Activity** | `planned`, `in_progress` | Visible in default queries | N/A (Already active) | Preserved |
| **Cancelled Activity** | `cancelled` | Excluded from default queries | Separate policy | Preserved |
| **Archived Completed** | `completed`, `now < purge_eligible_at` | Visible when `include_archived=True` | Allowed until deadline | Preserved with progress |
| **Expired Completed** | `completed`, `now >= purge_eligible_at` | Excluded from all queries (404) | Rejected with 409 Conflict | Physically deleted |
| **Progress Reports** | Owned by activity | Visible via progress history | Preserved on reopen | Physically deleted |
| **Audit Events** | Audit trail | Internal log | Preserved | Physically deleted |
| **Focus & Turns** | Conversation context | Visible in active conversation | N/A | Pruned on purge |
| **Proposals** | Assistant drafts | Visible during workflow review | N/A | Stripped to tombstone |
| **Idempotency Keys** | Replay deduplication | Checked on mutation retry | N/A | Tombstoned (`410 Gone`) |

---

## 3. Key Files Changed & Created

### Backend
- [`backend/app/core/config.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/core/config.py): Added `RETENTION_CLEANUP_*` settings.
- [`backend/app/main.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/main.py): Added async `lifespan` handler managing background cleanup worker.
- [`backend/app/modules/planner/models.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/models.py): Adjusted `ActivityIdempotency.activity_id` to `nullable=True` with `ondelete="SET NULL"`.
- [`backend/app/modules/planner/schemas.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/schemas.py): Added `include_archived` query parameter to `ActivityListQuery`.
- [`backend/app/modules/planner/router.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/router.py): Exposed `include_archived` on `/activities` endpoint.
- [`backend/app/modules/planner/service.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/service.py): Enforced immediate exclusion on get/list/update, and `410 Gone` on idempotent create replay for purged records.
- [`backend/app/modules/planner/progress_service.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/progress_service.py): Enforced `409 Conflict` on reopen attempt past deadline, and `404` for progress history queries on expired activities.
- [`backend/app/modules/planner/retention_service.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/retention_service.py): Implemented inspection and bounded batch cleanup service.
- [`backend/app/modules/planner/retention_worker.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/modules/planner/retention_worker.py): Implemented lifespan periodic cleanup worker with startup catch-up and graceful shutdown.
- [`backend/app/cli/retention.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/cli/retention.py): Maintenance CLI for dry-run inspection and manual batch execution.
- [`backend/app/ai/candidate_retrieval.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/candidate_retrieval.py): Excluded purge-eligible activities from AI candidates.
- [`backend/app/ai/workflow_service.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/workflow_service.py): Handled safe replay for proposals targeting purged records.

### Frontend
- [`frontend/src/api/assistant.ts`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/api/assistant.ts): Added `completed_at`, `purge_eligible_at` fields to `SavedActivity`, updated `listHouseholdActivities` with `includeArchived`, and added `reopenActivity` client method.
- [`frontend/src/features/planner/TypedAssistantSection.tsx`](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/TypedAssistantSection.tsx): Added Active/Archive toggle, completed date and retention deadline display, retention policy notice, and direct Reopen action with progress refresh.

### Tests & Documentation
- [`backend/tests/test_phase3d1_retention_cleanup.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_phase3d1_retention_cleanup.py): 4 database-backed lifecycle and purge tests (PASSED).
- [`backend/tests/test_phase3d2_archive_and_cleanup.py`](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_phase3d2_archive_and_cleanup.py): 3 focused end-to-end integration tests (PASSED).
- [`docs/Backend/Iteration-2/retention-architecture.md`](file:///Users/herilvyas/Desktop/BreatheWise/docs/Backend/Iteration-2/retention-architecture.md): Full retention specification, CLI usage, and boundaries.

---

## 4. Verification Checks & Results

| Check Suite | Command | Outcome |
| :--- | :--- | :--- |
| **Phase 3D.1 Retention Foundation** | `pytest tests/test_phase3d1_retention_cleanup.py` | 4/4 Passed (0.17s) |
| **Phase 3D.2 Check A, B, C (Lifecycle, Expiry/Replay, Worker)** | `pytest tests/test_phase3d2_archive_and_cleanup.py` | 3/3 Passed (0.19s) |
| **Frontend Lint** | `npm run lint` | Passed (2 warnings, 0 errors) |
| **Frontend Production Build** | `npm run build` | Passed (tsc -b && vite build) |

---

## 5. Important Remaining Limitations

1. **Stopped Machine / Inactive Process**:
   - The background retention scheduler requires the backend server process to be running. If the Mac is asleep or FastAPI is terminated, physical deletion pauses.
   - **Protection**: Logical exclusion is enforced at the database query layer (`purge_eligible_at <= now`), so expired data is never exposed. The next startup catch-up run will execute pending purges.
2. **Database Backups & Logs**:
   - Physical database backups created before a purge retain historical rows until backup expiration.
   - Server application logs contain operational metadata (counts, timestamps) but no raw activity bodies.
3. **Unlinked Free-Text**:
   - Free-form user inputs outside indexed conversation turns (e.g. unlinked past text notes) lack full provenance and cannot be retroactively parsed. Known conversation turns referencing purged activities are pruned automatically.

---

## 6. Overall Phase 3 Assessment

Phase 3 is **complete and verified** across all subphases:

- **Phase 3A (Hybrid Interpretation & Constraint Semantics)**:
  Delivered operation-specific typed contracts (`create_activity`, `update_activity`, `query_activities`), hybrid response envelope with user-facing messages, schedule type validation (`unscheduled`, `date_only`, `exact_time`), and bounded candidate envelopes.
- **Phase 3B (Bounded Conversation State & Activity Focus)**:
  Delivered explicit conversation lifecycle, bounded turn history (6 recent turns), backend-owned activity focus tracking with explicit source references, safe context resets, and context expiration.
- **Phase 3C (Progress Events, Corrections, Completion, Reopening)**:
  Delivered domain-owned progress reporting, unit conversion and validation, immutable correction chains (`corrected_by_id`), effective sum calculations, explicit completion with audit events, and optimistic versioning.
- **Phase 3D (Retention Enforcement, Archive, & Safe Cleanup)**:
  Delivered 30-day completed activity retention, immediate query exclusion on expiration, testing UI archive inspection and reopening, lifespan periodic cleanup task, bounded transactional purge execution, and safe replay tombstones.

---

## 7. Readiness for Phase 4 (Speech Input)

The backend data and AI contracts are stable, typed, and concurrency-safe. Phase 4 (Speech Input) can proceed with:
- **Audio Capture & Streaming**: Client-side microphone capture and chunking.
- **Whisper Speech-to-Text**: Local or provider-backed transcription feeding into the existing `/assistant/interpret` endpoint.
- **Kokoro Text-to-Speech**: Synthesizing the hybrid response's `message` field back to the user.
- **Zero Schema Churn**: All activity, progress, workflow, proposal, and conversation APIs established in Phase 3 remain unchanged.
