# BreatheWise Phase 8E.1 Handoff: Travel Classification & Sharing-Consent Foundation

## 1. Models, Rules & Changed Files
- `backend/app/modules/journeys/travel_consent.py`:
  - `TravelRequirement` (`required`, `not_required`, `unknown`), `TransportMode`, `SharingConsentStatus` (`not_asked`, `granted`, `declined`, `revoked`), `MatchingVisibilityLabel` (`Shareable`, `Unshareable`).
  - `evaluate_shared_ride_eligibility(...)`: Conservative fail-closed eligibility (requires `TravelRequirement.REQUIRED`, supported vehicle mode `car_driver`/`car_passenger`/`rideshare`, destination, and schedule).
  - `compute_material_trip_hash(...)`: SHA-256 over `household_id`, `subject_type`, `origin`, `destination`, `scheduled_date`, `scheduled_start`, `transport_mode` (excludes `title` and `notes`).
  - `derive_matching_label(...)`: Returns `Shareable` only when eligible, `granted`, `planned`, material hash matches, and actor is authorized.
- `backend/app/modules/journeys/models.py`: `ActivityTravelConsent` ORM model.
- `backend/alembic/versions/a1b2c3d4e5f6_add_activity_travel_consent.py`: Revision `a1b2c3d4e5f6` (revises `9e0f1a2b3c4d`), defaults `travel_requirement="unknown"`, `transport_mode="unknown"`, `consent_status="not_asked"`. Migration execution against PostgreSQL is pending (DB not reachable from sandbox).
- `backend/tests/test_travel_consent_8e1.py`: Parametrized eligibility and fail-closed label/material-hash tests.

## 2. Verification Results
- **Executed**:
  - `backend/.venv/bin/pytest backend/tests/test_travel_consent_8e1.py backend/tests/test_transactional_crud_8d.py backend/tests/test_target_and_duplicates_8c2.py backend/tests/test_context_snapshot_8c1.py backend/tests/test_crud_contracts_8b1.py backend/tests/test_voice_transcription.py -q`: **31 passed** in 0.11s.
- **Pending**:
  - `alembic upgrade head` against PostgreSQL and Phase 8D live PostgreSQL + LM Studio walkthrough.

## 3. Remaining Wiring for Phase 8E.2
- Wire `ActivityTravelConsent` grant/decline/revoke endpoints and mutation-path invalidation (material edits, cancellation, completion, reopening) + permission-scoped matching query.
