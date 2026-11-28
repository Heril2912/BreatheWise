# BreatheWise Iteration 6 — Phase 3A: Forecast Provider Feasibility

- **Date Checked:** 2026-11-28
- **Provisional Provider Selection:** Open-Meteo Air Quality API (`https://api.open-meteo.com/v1/air-quality`)
- **Official References:**
  - Open-Meteo Air Quality API Docs (`https://open-meteo.com/en/docs/air-quality-api`)

## 1. Supported Variables, AQI Conventions & Coverage
- **AQI Indices:** `us_aqi` (US EPA breakpoints) and `european_aqi` (EEA thresholds), plus sub-components (`pm2_5`, `pm10`, `nitrogen_dioxide`, `ozone`, `sulphur_dioxide`, `carbon_monoxide`).
- **Time Resolution & Horizon:** Hourly output (`hourly=`), `forecast_days` (0–7, default 5). Actual returned `hourly.time` and non-null values control usable coverage; missing values must remain `None` (never `0`).
- **Convention Rule:** `us_aqi` and `european_aqi` must never be relabelled as Indian NAQI.

## 2. Terms, Quotas, Attribution & Cache Constraints
- **Free Non-Commercial Tier:** Fair-use rate limits (e.g., up to 10,000 daily calls) for non-commercial use.
- **Commercial Use:** Requires paid Open-Meteo commercial API subscription and API key.
- **Attribution:** CC BY 4.0 — must visibly attribute Open-Meteo and Copernicus Atmosphere Monitoring Service (CAMS).

## 3. What Phase 3B Must Verify Against a Live Response
- Exact `hourly.time` alignment and `null` handling for requested coordinates.
- Returned `latitude`/`longitude` grid snapping vs. requested `GeoPoint`.
- Absence of `issued_at` if not returned in payload (keep `issued_at=None` rather than substituting `retrieved_at`).
