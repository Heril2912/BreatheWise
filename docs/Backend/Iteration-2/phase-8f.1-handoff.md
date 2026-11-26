# BreatheWise Phase 8F.1 Handoff: Travel-Consent API Integration

## 1. Integration Gaps Found & Fixed
- Added `backend/app/modules/journeys/router.py` exposing authenticated, CSRF-protected endpoints:
  - `GET /api/v1/households/{household_id}/activities/{activity_id}/travel-consent`
  - `POST /api/v1/households/{household_id}/activities/{activity_id}/travel-consent/grant`
  - `POST /api/v1/households/{household_id}/activities/{activity_id}/travel-consent/decline`
  - `POST /api/v1/households/{household_id}/activities/{activity_id}/travel-consent/revoke`
- Registered `journeys_router` in `backend/app/main.py`.

## 2. Verification Results & Pending Checks
- **Executed**:
  - `cd backend && .venv/bin/python -c "from app.main import app; print('app ok')"`: **app ok**.
  - `backend/.venv/bin/pytest tests/test_travel_consent_8e2.py tests/test_travel_consent_8e1.py -q`: **8 passed** in 0.03s.
- **Pending for Phase 8F.2**:
  - `alembic upgrade head` against PostgreSQL, 390px/1440px browser UI checks, and connected live typed + voice walkthrough (`./tools/bw-stt`, `bw-tts`, LM Studio, PostgreSQL).
