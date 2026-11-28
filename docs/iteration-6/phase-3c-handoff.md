# BreatheWise Iteration 6 — Phase 3C Handoff

## 1. Repository State
- **Branch:** `main`
- **HEAD Commit:** `56ed258` (`Ver 2.9.1 Frontend 2.0`)

## 2. Storage, Cache Identity & Coalescing
- **Model:** `ForecastSnapshot` in [backend/app/ai/models.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/models.py) (uses `JSONType` for SQLite/PostgreSQL compatibility).
- **Cache Service:** [backend/app/ai/forecast_cache.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/forecast_cache.py)
  - `build_forecast_cache_key(...)`: Canonical SHA-256 of `(contract_version, provider_id, aqi_convention, round(lat, 4), round(lon, 4), sorted(variables), forecast_days)`.
  - `ForecastCacheService.get_or_fetch_forecast(...)`: Enforces `contract_version` and `expires_at > now` on every read; coalesces concurrent equivalent in-flight fetches per-process using `asyncio.Task` + `asyncio.shield`.
  - `cleanup_expired_snapshots(...)`: Bounded batch deletion.

## 3. Files Changed
- [backend/app/ai/models.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/models.py)
- [backend/app/ai/forecast_cache.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/forecast_cache.py)
- [backend/tests/test_forecast_cache_3c.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_forecast_cache_3c.py)
- [docs/iteration-6/phase-3c-handoff.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-3c-handoff.md)

## 4. Verification Results
- **Deterministic Tests (SQLite in-memory + `httpx.MockTransport`):** `test_forecast_cache_3c.py`, `test_forecast_adapter_3b.py`, `test_environmental_resolver_3a.py` → all passed.
- **Live PostgreSQL & Live Provider:** Blocked in sandbox (PostgreSQL not running; no outbound network access).

## 5. Phase 4 / Master-Plan 6D Entry State
- Phase 4 can call `ForecastCacheService.get_or_fetch_forecast(...)` before `WorkflowService.apply_proposal(...)` to evaluate AQI thresholds and attach environmental advice.
