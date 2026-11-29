# BreatheWise Iteration 6 — Phase 6 Consolidated Handoff (6A + 6B)

## 1. Overall Iteration 6 Status
- **Status:** **Implementation complete; specified live acceptance remains unverified** (PostgreSQL, LM Studio, outbound Open-Meteo network, live browser, and live voice/audio services are unavailable in this sandbox).
- **Branch & HEAD:** `main` (`main...origin/main [ahead 1]`) @ `e0155cb` (with Phase 6A/6B verification test additions in working tree).

## 2. Consolidated Phase 6A & 6B Findings and Repairs
- **6A Findings & Targeted Repairs:**
  - `classify_environmental_question` in `backend/app/ai/environmental_pipeline.py`: fixed precedence so home-guidance questions mentioning AQI (e.g. *"What can we do at home when outdoor air quality is poor?"*) classify as `HOME_GUIDANCE` rather than `AQI`.
  - `answer_environmental_question` in `backend/app/ai/environmental_pipeline.py`: fixed `ResolvedPlace` attribute access (`getattr(place, "location_label", None)` instead of `place.resolved_name`).
- **Contracts & Conventions Verified:**
  - AQI convention: `US_EPA` (`us_aqi` from Open-Meteo Air Quality API).
  - Evidence registry: `epa-aqi-basics-2024`, `open-meteo-cams-2026`, `epa-air-cleaners-home-2024`.
  - Upcoming reassessment bounds: `UPCOMING_HORIZON_DAYS = 5`, `UPCOMING_MAX_ACTIVITIES = 10`, `UPCOMING_MAX_PROVIDER_REQUESTS = 4`.
  - Read-only environmental route: `AssistantEnvironmentalReadResponse` (`result_kind = "environmental_read"`) with independent `weather_available` and `aqi_available` fields.

- **Deterministic Environmental Speech:**
  - `SpeechFormatter.format_environmental_speech_summary` (`backend/app/ai/speech_formatter.py`) maps validated `official_category`, `time_precision`, `sample_offset_minutes`, and relative date/time (`tz_name`) into concise 1–2 sentence warnings without a second LLM call, numeric AQI, or provider/cache details.
  - Wired into `format_proposal`, `format_apply_outcome`, `router.py`, and `turn_orchestrator.py` (with opt-in `AQI_SPEECH_COMPOSED` diagnostic logging under `AQI_DIAGNOSTIC_LOGS=true`).
- **Evidence Classification:**
- **Deterministic Fixture Evidence (Passed):**
  - `test_iteration6_phase6a_integration.py`, `test_environmental_evaluator_4a.py`, `test_environmental_pipeline_4b.py`, `test_environmental_acceptance_4c.py`, `test_typed_loop_end_to_end.py` → **24 passed, 1 warning**.
  - Covers: routing boundaries, outdoor create/review/apply/replay, cross-date/description-only/indoor-transition update reassessment, bounded upcoming reassessment, advice lifecycle/deduplication, and read-only environmental/home-guidance responses.
- **Frontend Build & Typecheck (Passed):**
  - `npx tsc --noEmit && npm run build` → **passed** (`tsc -b` + `vite build` succeeded).
- **Unverified in Sandbox (Environment Blockers):**
  - **Live PostgreSQL:** `psql` not installed / database server unavailable.
  - **Live LM Studio:** `lmstudio` not installed / local model server unavailable.
  - **Live Forecast / Weather Provider:** Outbound network unavailable; normalized weather provider is not configured.
  - **Live Browser (390px / 1440px):** `chromium` / `google-chrome` not installed.
  - **Live Voice (STT/TTS):** Audio devices and live STT/TTS services unavailable.

## 4. Files Changed During Phase 6
- [backend/app/ai/environmental_pipeline.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/app/ai/environmental_pipeline.py)
- [backend/tests/test_iteration6_phase6a_integration.py](file:///Users/herilvyas/Desktop/BreatheWise/backend/tests/test_iteration6_phase6a_integration.py)
- [docs/iteration-6/phase-6-handoff.md](file:///Users/herilvyas/Desktop/BreatheWise/docs/iteration-6/phase-6-handoff.md)

## 5. Manual Acceptance Checklist for Live Environment
1. Start PostgreSQL, backend (`uvicorn app.main:app`), frontend (`npm run dev`), and LM Studio.
2. Run an outdoor create → inline review → **Keep original plan** → verify single saved activity and readback.
3. Move the activity to another date/time → verify updated advice, same activity ID, and cancellation removal.
4. Ask *"How is the air quality tomorrow morning?"* and *"What can we do at home when outdoor air quality is poor?"* → verify `environmental_read` card and zero activity writes.
5. Inspect 390px and 1440px viewports for inline alignment, wrapped actions, `<details>` disclosure, and stationary composer.
6. Run one short voice turn to confirm speech/card/text parity.
