# BreatheWise Voice Phase 2A.1 Handoff
## Activity Domain, Persistence, and Contracts

**Date**: 2026-11-24 (Asia/Kolkata)  
**Status**: Completed and Verified  
**Milestone**: Voice Phase 2A.1 (Foundation for Voice Phase 2)  
**Branch**: `main`

---

### 1. Checkpoint Scope and Observed Completion Status

This checkpoint completes the foundational activity domain without invoking any AI or language models:
- **Repository Inspection & Ownership**: Confirmed `backend/app/modules/planner` as the single authoritative domain owner for activities and activity events. No duplicate or assistant-only task tables were created.
- **Persistence & Migration**: Implemented the minimum activity record schema (`activities`), event audit trail (`activity_events`), and scoped create-replay prevention (`activity_idempotency`). Added Alembic migration `b71d4918e2c0_create_activity_and_events_tables.py` linked to head `df0df20b011a`.
- **Strict Contracts**: Implemented Pydantic v2 schemas for manual activity creation, updates (with explicit patch and field-clearing semantics), query/list with pagination, and discriminated union contracts for future AI interpretation outcomes (`propose`, `clarify`, `query`, `no_action`) and validated proposals.
- **Application Services**: Implemented `ActivityService` handling authorized creation with replay protection, single record retrieval, filtered SQL-level querying, and optimistic-concurrency controlled updates emitting durable domain events (`activity_created`, `activity_updated`).
- **Permission & Security Boundaries**: Enforced active household membership, adult self-only assignment (preventing arbitrary cross-adult assignment), and strict active guardianship requirement for child activities. Enforced privacy preferences for adult activity visibility.

---

### 2. Activity Domain Owner and Changed Files

- **Domain Owner**: `backend/app/modules/planner`
- **Changed & Added Files**:
  1. `backend/app/modules/planner/models.py`: Defines SQLAlchemy models `Activity`, `ActivityEvent`, and `ActivityIdempotency`.
  2. `backend/app/modules/planner/schemas.py`: Defines Pydantic validation contracts with extra field forbidding, patch rules, and AI discriminated types.
  3. `backend/app/modules/planner/service.py`: Implements domain logic, validation, subject authorization, optimistic concurrency, and idempotency.
  4. `backend/alembic/versions/b71d4918e2c0_create_activity_and_events_tables.py`: Alembic migration script for PostgreSQL schema.
  5. `backend/alembic/env.py`: Registered planner models in Alembic target metadata.
  6. `backend/tests/conftest.py`: Registered planner models in SQLite test harness setup.
  7. `backend/tests/test_activities.py`: 13 comprehensive unit and integration tests covering CRUD, optimistic concurrency, permissions, idempotency, rollback, and contracts.

---

### 3. Supported Fields, Schedule & Edit Semantics

#### Supported Fields
- `id`: UUID primary key.
- `household_id`: UUID scoped to parent household.
- `creator_user_id`: UUID derived from authenticated principal context.
- `subject_type`: `'adult'` or `'child'`.
- `subject_user_id`: UUID referencing adult `users.id` (when `subject_type='adult'`).
- `subject_child_id`: UUID referencing `child_profiles.id` (when `subject_type='child'`).
- `title`: String (1-200 characters, whitespace stripped).
- `description`: Optional text (up to 2000 characters).
- `location`: Optional string (up to 200 characters).
- `status`: String enum (`'planned'`, `'in_progress'`, `'completed'`, `'cancelled'`).
- `scheduled_date`: Optional ISO date (`YYYY-MM-DD`).
- `scheduled_start`: Optional timezone-aware datetime (UTC).
- `scheduled_end`: Optional timezone-aware datetime (UTC), strictly after `scheduled_start`.
- `version`: Integer monotonic counter starting at 1.
- `created_at` / `updated_at`: Timezone-aware timestamps.

#### Schedule Semantics
Three distinct mutually exclusive states are supported:
1. **Unscheduled**: `scheduled_date` is None and `(scheduled_start, scheduled_end)` are None.
2. **Date-only**: `scheduled_date` is specified; `scheduled_start` and `scheduled_end` must be None. Date-only values are never converted into midnight timestamps.
3. **Exact Instant**: `scheduled_start` is set; `scheduled_date` must be None; `scheduled_end` is optional but if set must be strictly greater than `scheduled_start`.

#### Edit & Patch Semantics
- Omitted fields remain unchanged.
- `clear_fields` permits explicitly unsetting optional fields: `'description'`, `'location'`, `'scheduled_date'`, `'scheduled_start'`, `'scheduled_end'`, or `'schedule'`.
- Setting a field while simultaneously listing it in `clear_fields` is rejected with HTTP 422 / validation error.
- Required and protected fields (`title`, `status`, `id`, `household_id`, `creator_user_id`, `version`, timestamps) cannot be cleared.
- Extra/unknown fields in client payloads are strictly forbidden (`extra="forbid"`).

---

### 4. Actor, Subject & Privacy Boundaries

- **Actor vs Subject**:
  - Authenticated session determines `actor_user_id`. Payloads cannot dictate actor identity.
  - An adult member can only create and edit activities for **themselves**. Cross-adult activity creation or assignment is rejected with HTTP 403.
- **Child Activities**:
  - Creating or editing an activity for a managed child profile (`subject_type='child'`) strictly requires the actor to have an active `GuardianRelationship` for that child in the household.
  - Non-guardian administrators and non-guardian members are denied with HTTP 403.
- **Visibility & Existence Disclosure**:
  - Actors outside the household receive HTTP 404 (preventing record existence disclosure).
  - Inside the household, child activities are visible only to active guardians of that child (non-guardians receive 404).
  - Adult activities respect persisted `PrivacyPreference`:
    * `'household'`: All active household members can view.
    * `'selected_adults'`: Only adults included in `selected_adult_ids` can view.
    * `'private'` (default): Only the creator/subject can view (other adults receive 404).

---

### 5. Transaction, Concurrency, Idempotency, and Events

- **Transaction Integrity**: Mutations, domain events, and idempotency records are written within the caller's transaction. Unhandled failures roll back all modifications cleanly.
- **Optimistic Concurrency**: Updates require `expected_version`. If `activity.version != expected_version`, HTTP 409 Conflict is returned with a descriptive message. Successful updates advance `version` monotonically.
- **Idempotency**: Scoped to `(household_id, actor_user_id, operation, idempotency_key)`:
  - Exact payload replay returns the existing committed entity (`is_replayed=True`).
  - Conflicting payload reuse raises HTTP 409 Conflict.
- **Domain Events**: Emits `activity_created` on insert and `activity_updated` on update. Events record actor, activity ID, household, and JSON diffs in `activity_events`.

---

### 6. Verification Environment and Executed Checks

- **Test Harness**: In-memory SQLite isolated database with full foreign key constraints and schema lifecycle in `backend/tests/conftest.py`.
- **Unit and Integration Suite**:
  - `backend/tests/test_activities.py` (13 passed in 0.13s):
    1. `test_create_and_retrieve_activity_fresh_session`
    2. `test_list_activities_with_bounded_pagination`
    3. `test_edit_one_field_preserves_untouched_fields`
    4. `test_explicit_optional_field_clearing`
    5. `test_schedule_clearing`
    6. `test_invalid_schedule_and_contract_validations`
    7. `test_cross_household_denial`
    8. `test_other_adult_activity_access_privacy_policy`
    9. `test_managed_child_permission_boundaries`
    10. `test_stale_version_rejection_and_concurrency`
    11. `test_idempotent_creation_replay_and_conflict`
    12. `test_rollback_leaves_no_partial_records`
    13. `test_future_assistant_contracts_validation`
  - Full backend regression suite (`backend/.venv/bin/pytest`): **48 passed** (Auth, Invitations, Households, Child Profiles & Privacy, Performance Benchmarks, Activities).
  - Static Code Analysis: `backend/.venv/bin/ruff check .`: **All checks passed clean** (0 warnings, 0 errors).

---

### 7. Known Limitations and Deferred Decisions

1. **Child Activity Direct Assignment by Non-Guardians**: Non-guardian administrators cannot assign activities to children. Any broader cross-guardian or admin delegation policy remains deferred.
2. **Adult Cross-Assignment**: Adult-to-adult activity delegation or shared collaborative ownership is not enabled in this checkpoint; each adult owns their personal tasks.
3. **No Recurrence or Journey Linkage**: Recurrence, multi-stop journey validation, and environmental air triggers are intentionally deferred to owning feature iterations.
4. **No HTTP Endpoints for Activities**: Manual HTTP router and endpoint integration are part of Voice Phase 2A.2.

---

### 8. Phase 2A.2 Readiness

The activity domain, persistence schema, migrations, and application services are ready for Phase 2A.2:
- Service methods `ActivityService.create_activity`, `ActivityService.get_activity`, `ActivityService.list_activities`, and `ActivityService.update_activity` are directly callable from FastAPI dependency-injected route handlers.
- Standard HTTP status mappings are established (404 for inaccessible, 403 for unauthorized subject, 409 for version/idempotency conflict, 422 for schedule/range errors).
- **Next Explicit Step**: Phase 2A.2 — HTTP router implementation (`/api/v1/households/{household_id}/activities`), CSRF/session dependency integration, and HTTP-level verification.
