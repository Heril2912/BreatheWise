# BreatheWise Phase 8E.2 Handoff: Consent Service & Matching-Candidate Query

## 1. Domain Service & Matching Query
- `backend/app/modules/journeys/service.py`:
  - `TravelConsentService.grant_consent(...)`, `decline_consent(...)`, `revoke_consent(...)`: Enforce active household membership and guardian authority for child journeys, validate eligibility and `expected_material_hash`, and record `consent_actor_id`, `consent_purpose="household_journey_matching"`, `granted_material_hash`, and `consent_updated_at`.
  - `TravelConsentService.invalidate_on_lifecycle_or_material_change(...)`: Revokes active grants on material/lifecycle changes.
  - `TravelConsentService.query_matching_candidates(db, household_id, actor_id, limit=20)`: Returns bounded `MatchingCandidateRecord` items (`activity_id`, `household_id`, `subject_type`, `origin`, `destination`, `scheduled_date`, `scheduled_start`, `transport_mode`, `granted_material_hash`) for `Shareable` journeys only, excluding parent activity title/notes.

## 2. Verification Results
- **Executed**:
  - `backend/.venv/bin/pytest backend/tests/test_travel_consent_8e2.py backend/tests/test_travel_consent_8e1.py -q`: **8 passed** in 0.03s.
- **Pending Live Verification**:
  - `alembic upgrade head` against PostgreSQL, live PostgreSQL + LM Studio walkthrough (Phase 8D + 8E.2), and UI 390px/1440px browser check.

## 3. Phase 8F Entry Requirements
- Run `cd backend && .venv/bin/alembic upgrade head` against PostgreSQL, then execute the live typed + voice walkthroughs with `./tools/bw-stt` and `bw-tts`.
