# BreatheWise Iteration 6 — Phase 3B Handoff

## 1. Repository State
- **Branch:** `main`
- **HEAD Commit:** `56ed258` (`Ver 2.9.1 Frontend 2.0`)

## 2. Verified Provider Endpoint & Corrections to 3A
- **Verified Endpoint:** `https://air-quality-api.open-meteo.com/v1/air-quality` (corrected from `api.open-meteo.com/v1/air-quality` in 3A).
- **Default Variables & Convention:** `us_aqi`, `pm2_5`, `pm10` with explicit `aqi_convention="US_EPA"`, `timezone="UTC"`, `forecast_days=5`.
- **Attribution & Terms:** CC BY 4.0 (Open-Meteo / Copernicus Atmosphere Monitoring Service (CAMS)).

## 3. Adapter, Service & Coverage Semantics
- **Module:** [backend/app/ai/forecast_adapter.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/forecast_adapter.py)
  - `OpenMeteoAirQualityAdapter`: Async `httpx` client with `connect=3.0s`, `read=5.0s`, `total=8.0s`, `MAX_ATTEMPTS=2` (retries only `TimeoutException`, `ConnectError`, and HTTP `429/502/503/504`). Sends only public parameters (`latitude`, `longitude`, `hourly`, `timezone`, `forecast_days`).
  - `normalize_open_meteo_response(...)`: Rejects mismatched array lengths, duplicate/out-of-order timestamps, and missing required variables; preserves `None` for missing values and `issued_at=None` when not supplied; computes `ForecastCoverageStatus` (`COMPLETE`, `PARTIAL`, `UNAVAILABLE`).
  - `retrieve_air_quality_forecast(...)`: Internal service entry point for Phase 3C.

## 4. Files Changed
- [backend/app/ai/forecast_adapter.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/forecast_adapter.py)
- [backend/tests/test_forecast_adapter_3b.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_forecast_adapter_3b.py)
- [docs/iteration-6/phase-3b-handoff.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-3b-handoff.md)

## 5. Verification Results
- **Deterministic Tests (Mocked `httpx.MockTransport`):** `test_forecast_adapter_3b.py`, `test_environmental_resolver_3a.py`, `test_environmental_eligibility_2b.py` → all passed.
- **Live Provider / API / Browser:** Not run in sandbox (no outbound network access).

## 6. Phase 3C Entry Points
- Phase 3C will wrap `retrieve_air_quality_forecast(...)` with shared persistent caching, freshness (`expires_at`), coverage checks, and request coalescing.
