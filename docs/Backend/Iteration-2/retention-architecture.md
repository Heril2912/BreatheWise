# BreatheWise Retention Architecture & Safe Cleanup Specification

## 1. Overview & Retention Categories

BreatheWise enforces strict data lifecycle invariants to ensure member privacy, bounded storage growth, and contextual safety across both manual operations and AI assistant interpretation.

### Explicit Retention Categories

| Category | Retention Invariant | Query / Archive Visibility | Purge Eligibility |
| :--- | :--- | :--- | :--- |
| **Active Activities** (`planned`, `in_progress`) | Retained indefinitely while active. Never purge-eligible. | Default queries return active activities. | `purge_eligible_at = None` |
| **Cancelled Activities** (`cancelled`) | Retained in cancelled state until explicit user deletion or lifecycle policy. | Excluded from default active queries. | `purge_eligible_at = None` |
| **Completed Activities (Unexpired)** (`completed`, `now < purge_eligible_at`) | Retained for 30 days following authoritative `completed_at` timestamp. | Excluded from active queries; visible in Archive view (`include_archived=True`). | `purge_eligible_at = completed_at + 30 days` |
| **Completed Activities (Expired)** (`completed`, `now >= purge_eligible_at`) | Excluded immediately from all queries, candidate retrieval, and reopening even before physical purge. | Immediately hidden (returns 404/excluded). | Eligible for physical database purge. |
| **Progress Reports** | Owned by activity; tracks progress and corrections. | Visible with activity. | Purged atomically when parent activity is purged. |
| **Activity Events** | Audit trail of mutations/events. | Internal audit log. | Purged atomically when parent activity is purged. |
| **Activity Focus & Conversation Turns** | AI contextual focus and assistant turns. | Used for conversation context window. | Focus removed; turns mentioning purged activity title/ID pruned. |
| **Assistant Proposals & Clarifications** | AI proposal drafts and candidate snapshots. | Used during proposal review loop. | References nulled; content stripped to minimal tombstone (`{"purged": true}`). |
| **Idempotency Records** | Replay deduplication tokens. | Checked on mutation retry. | Nulls `activity_id` as tombstone, responding with HTTP 410 Gone on replay. |

---

## 2. Lifecycle Invariants

1. **Authoritative Clock**:
   - `completed_at` is set when an activity transitions to `completed`.
   - `purge_eligible_at = completed_at + 30 days`.
   - **Repeated Completion**: Idempotent re-completion does **not** move or extend the existing `purge_eligible_at` deadline.
2. **Reopening Semantics**:
   - Reopening an activity before its purge deadline (`now < purge_eligible_at`) clears `completed_at = None` and `purge_eligible_at = None`. The activity transitions back to `planned` or `in_progress` with progress reports preserved.
   - Reopening attempt at or after deadline (`now >= purge_eligible_at`) is **strictly rejected with HTTP 409 Conflict**, even if physical deletion has not yet executed.
3. **Immediate Expiry Exclusion**:
   - All query endpoints (`GET /activities`, `GET /activities/{id}`, `GET /activities/{id}/progress/history`) and AI candidate retrieval services immediately exclude records where `purge_eligible_at <= now`.

---

## 3. Physical Purge Execution & Bounded Cleanup

Cleanup is orchestrated via `RetentionCleanupService` (`app.modules.planner.retention_service.py`):
- **Bounded Batches**: Processes configurable batches (`batch_size=50`, `max_total=500`).
- **Deterministic Ordering**: Always purges oldest `purge_eligible_at` records first.
- **Short Transaction per Activity**: Each activity and its dependent records are purged in an isolated short transaction with row-level locking (`with_for_update(skip_locked=True)`), preventing long-running table locks.
- **Derived Context Sanitization**:
  - `ActivityProgressReport`: Physically deleted (including correction chains).
  - `ActivityEvent`: Physically deleted.
  - `ActivityFocus`: Deleted.
  - `AssistantProposal`: References (`target_activity_id`, `applied_activity_id`) cleared to `None`; `proposed_changes` replaced with `{"purged": true, "note": "Purged under 30-day retention policy"}`.
  - `AssistantClarification`: Purged activity ID removed from `candidate_activity_ids`.
  - `ConversationTurn`: Pruned if mentioning purged activity title or ID.
  - `ActivityIdempotency`: Foreign key nulled as tombstone to return HTTP 410 Gone.

---

## 4. Background Scheduler & Worker (Phase 3D.2)

A background retention worker runs inside the FastAPI application lifespan (`app.modules.planner.retention_worker.py`):
- **Configuration**:
  - `RETENTION_CLEANUP_ENABLED` (default: `True`)
  - `RETENTION_CLEANUP_INTERVAL_SECONDS` (default: `3600` / 1 hour)
  - `RETENTION_CLEANUP_BATCH_SIZE` (default: `50`)
  - `RETENTION_CLEANUP_MAX_TOTAL` (default: `500`)
- **Startup Catch-up**: Performs an initial non-blocking bounded cleanup check immediately after the server boots.
- **Offloading**: Database operations run in worker threads via `asyncio.to_thread` using dedicated sessions (`SessionLocal`).
- **Concurrency Protection**:
  - Process level: `asyncio.Lock` ensures only one cleanup loop iteration runs at a time within a single process.
  - Database level: `with_for_update(skip_locked=True)` prevents conflict when multiple backend instances or CLI workers run against the same database.
- **Graceful Shutdown**: On application termination, the background task receives a cancellation signal and cleanly finishes or aborts without orphan transactions.

---

## 5. Maintenance CLI

A dedicated maintenance CLI is available for dry-run inspection and manual purge execution:

```bash
# Dry-run inspection (zero mutations)
python -m app.cli.retention inspect --limit 100

# JSON output dry-run
python -m app.cli.retention inspect --household-id <UUID> --json

# Execute bounded batch cleanup
python -m app.cli.retention purge --batch-size 50 --limit 500
```

---

## 6. System Limitations & Boundaries

1. **Sleeping / Stopped Machine**:
   - The background scheduler only executes while the backend server process is actively running. If the server is stopped or host machine asleep, purge execution is deferred until the next startup catch-up run.
   - **Privacy Guard**: Expired records (`purge_eligible_at <= now`) are logically inaccessible immediately, ensuring zero information leakage even if physical deletion is delayed.
2. **Backups & External Logs**:
   - Database backups taken prior to physical purge retain deleted records until those backups rotate under infrastructure retention.
   - Server application logs contain non-sensitive metadata (counts, timestamps, UUIDs) and do not log full activity bodies.
3. **Arbitrary Free-Text**:
   - Free-form user inputs outside indexed conversation turns (e.g. historical unlinked text) cannot be retroactively parsed with 100% provenance. Explicit conversation turns referencing purged activity titles or IDs are pruned automatically.
