# BreatheWise Phase 3C Compact Handoff: Activity Progress, Corrections, and Lifecycle Verification

**Date:** 2026-11-24  
**Branch:** `backend-ai`  
**Status:** Complete & Verified  

---

## 1. Executive Summary

Phase 3C establishes domain-owned progress reporting, non-destructive progress corrections, explicit activity completion, and reopening lifecycle controls for BreatheWise. It bridges authoritative manual REST endpoints (Phase 3C.1) with the typed, context-aware AI assistant loop (Phase 3C.2).

Household members can self-report additive progress (e.g., *"I walked fifteen minutes"*), issue corrections replacing specific saved reports without double-counting (e.g., *"Actually ten, not fifteen"*), explicitly mark activities completed (setting authoritative `completed_at` and `purge_eligible_at`), and reopen completed activities. All operations require explicit review before mutation, re-verify domain permissions and optimistic versions at apply time, and log traceable domain events (`progress_reported`, `progress_corrected`, `activity_completed`, `activity_reopened`).

All **142 backend tests** pass cleanly, frontend builds without TypeScript or Vite errors, and real multi-turn scenarios were evaluated against local model `qwen/qwen3-4b-2507` at `http://127.0.0.1:1234/v1`.

---

## 2. Architecture & Domain Contracts

### 2.1 Progress & Lifecycle Domain Invariants
- **Progress vs. Status**: Self-reported progress recording (duration in minutes/hours, counts like repetitions/steps) is fundamentally decoupled from lifecycle state transitions or sensor telemetry.
- **Reporting Invariant**: When progress is reported on a `planned` activity, the activity automatically transitions to `in_progress` and increments its record version.
- **No Automatic Completion**: Progress accumulation **never** completes an activity automatically. Completion requires an explicit completion action from the user.
- **Completed Activity Protection**: Progress cannot be reported or edited on a `completed` or `cancelled` activity (`422 Unprocessable Content`). Reopening is required first.
- **Additive Accumulation**: Reports are strictly additive. Each progress report is an immutable record in `activity_progress_reports`.
- **Traceable Correction**: Corrections do NOT delete historical reports. Instead, a new report is created with `correction_of_id` pointing to the original report, and the original report is transitioned to `status="corrected"` with `corrected_by_id` set. Aggregate summaries calculate duration and counts exclusively from active records, preventing double-counting.
- **Explicit Completion & Reopening**:
  - `complete_activity` sets `completed_at = now` and `purge_eligible_at = now + 30 days`.
  - `reopen_activity` resets status to `planned` or `in_progress`, clears `purge_eligible_at`, and preserves all historical progress events intact.
- **Subject Privacy & Authorization**: Progress reporting enforces `can_report_progress`, distinguishing write permissions from view-only adult privacy settings and child guardianship rules.

### 2.2 Database Entities & Migration
- **Migration**: `backend/alembic/versions/8d9e0f1a2b3c_add_activity_lifecycle_and_progress_reports.py`
  - Added `completed_at` (DateTime TZ) and `purge_eligible_at` (DateTime TZ, indexed) to `activities`.
  - Created `activity_progress_reports` table with compound index `ix_activity_progress_lookup (activity_id, status)`.
  - Linked foreign keys: `correction_of_id` and `corrected_by_id` with cascading integrity.

---

## 3. Operations & Conversational Schemas (Phase 3C.2)

### 3.1 Supported Assistant Operations
Schema and Prompt bumped to version **`2026-11-24.v4`**:
1. `report_progress`:
   - Raw payload: `target_activity_id`, `progress_kind` (`duration` | `count`), `amount` (gt=0, max=1,000,000), `unit` (`minutes`, `hours`, `repetitions`, `steps`, `km`, `meters`, `sessions`), optional `occurrence_time`, optional `note`.
   - Preview contract (`ReportProgressPreview`): projects current totals, self-reported amount, and projected new totals.
2. `correct_progress`:
   - Raw payload: `target_activity_id`, optional `target_report_id` (resolves to most recent active report if omitted), `amount`, `unit`, optional `correction_reason`.
   - Preview contract (`CorrectProgressPreview`): captures `target_report_id`, original amount, corrected amount, and projected recalculated totals without double-counting.
3. `complete_activity`:
   - Raw payload: `target_activity_id`, optional `completion_time`.
   - Preview contract (`CompleteActivityPreview`): captures `previous_status`, `completion_time`, target version.
4. `reopen_activity`:
   - Raw payload: `target_activity_id`, optional `target_status` (`planned` | `in_progress`).
   - Preview contract (`ReopenActivityPreview`): captures `previous_status`, `target_status`, target version.

### 3.2 Proposal Application & Idempotency
- `WorkflowService.apply_proposal` branches on all supported operations.
- Application re-locks target activity with `SELECT ... FOR UPDATE`, checks version concurrency (`target_act.version == prop.target_version`), and calls `ProgressService`.
- Idempotent: repeated application safely replays the existing outcome.

---

## 4. Testing & Verification Summary

### 4.1 Automated Deterministic Suite
- **142 tests passing** across the entire backend repository:
  - `test_phase3c1_progress_lifecycle.py` (6 passed): unit validations, additive summary aggregation, correction chaining, double-counting prevention, completion/reopening lifecycle, and HTTP idempotency.
  - `test_phase3c2_conversational_progress.py` (3 passed): conversational report progress preview + apply, correction preview + apply, complete activity + blocked progress on completed + reopen activity.
  - `test_phase3a*` & `test_phase3b*` suites (all passing): contract validations, multi-turn clarification, conversation focus, target override.
  - Full activity and authorization regression suites (all passing).

### 4.2 Frontend Verification
- TypeScript client contracts updated in `frontend/src/api/assistant.ts`.
- `TypedAssistantSection.tsx` updated with custom review cards for:
  - `ReportProgressProposalView` (displaying projected duration/count additions).
  - `CorrectProgressProposalView` (displaying old amount &rarr; new amount and revised total).
  - `CompleteActivityProposalView` (displaying status transition to completed).
  - `ReopenActivityProposalView` (displaying status transition back to active).
  - Household activities inspector includes inline progress history and summary inspection drawer.
- `npm run build` compiled cleanly without warnings or errors.

### 4.3 Live LM Studio Evaluation (`qwen/qwen3-4b-2507`)
Evaluated via `tests/eval_phase3c2_lmstudio.py` on local endpoint `http://127.0.0.1:1234/v1`:
- **Scenario 1 ("I walked fifteen minutes")**: Produced valid `propose` with `operation="report_progress"`, `amount=15.0`, `unit="minutes"`, referencing focus ID.
- **Scenario 2 ("Actually ten, not fifteen")**: Produced valid `propose` with `operation="correct_progress"`, `amount=10.0`, `unit="minutes"`, with correction reason.
- **Scenario 3 ("Finished my walk")**: Produced valid `propose` with `operation="complete_activity"`.
- **Scenario 4 ("Reopen my walk")**: Produced valid `propose` with `operation="reopen_activity"` with `target_status="planned"`.

---

## 5. Scope Boundaries & Next Phase (Phase 3D)

### Completed in Phase 3C:
- Self-reported progress events, units, and aggregation.
- Immutable progress corrections with link traceability.
- Explicit completion and reopening with `completed_at` and `purge_eligible_at`.
- Conversational progress interpretation, preview cards, and transactional execution.

### Deferred to Phase 3D:
- Archive views filtering by `completed_at` or `purge_eligible_at`.
- Scheduled background purge jobs for activities older than 30 days.
- Derived-memory and conversation context pruning for purged activities.
- Permanent retention policy audit and verification.
