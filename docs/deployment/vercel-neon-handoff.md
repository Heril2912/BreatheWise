# BreatheWise — Vercel + Neon Free Deployment Handoff

Prepared 29 November 2026 · Branch: `deploy/vercel` (branched from `main` at `0058ef7`, not pushed or published).

---

## 1. Branch & Preparation Status

- **Branch**: `deploy/vercel` (created from `main`, `main` is untouched).
- **Status**: Deployment-ready configuration implemented and locally verified. No cloud resources were provisioned, no billing was enabled, and nothing was pushed or published.

---

## 2. Files Changed / Added & Purpose

| File | Purpose |
| :--- | :--- |
| [vercel.json](../../vercel.json) | Root Vercel Services configuration combining `frontend/` (Vite) and `backend/` (FastAPI `app/main.py`) under one origin, routing `/api`, `/api/(.*)`, `/health`, and `/health/(.*)` to `backend` before `/(.*)` to `frontend`. |
| [frontend/vercel.json](../../frontend/vercel.json) | SPA rewrite (`/(.*) -> /index.html`) so direct browser refreshes on nested frontend routes work while static assets in `dist/` are served directly. |
| [backend/.python-version](../../backend/.python-version) | Pins Python `3.14` to match `backend/requirements.txt` and Vercel's supported Python 3.14 runtime. |
| [backend/app/core/database.py](../../backend/app/core/database.py) | Normalizes `postgres://` and `postgresql://` URLs to `postgresql+psycopg://`. When `VERCEL=1`, uses `NullPool` (delegating pooling to Neon's PgBouncer `-pooler`), sets `connect_timeout=10` for Neon Free scale-to-zero wake-up, and enforces `sslmode=require` for non-localhost hosts. Preserves local `pool_size=5` behavior untouched. |
| [backend/alembic/env.py](../../backend/alembic/env.py) | Supports `DIRECT_DATABASE_URL` for running Alembic migrations against Neon's unpooled direct connection while keeping `DATABASE_URL` for runtime. |
| [frontend/src/shared/featureFlags.ts](../../frontend/src/shared/featureFlags.ts) | Adds `isVoiceEnabled()` (`import.meta.env.VITE_VOICE_ENABLED !== 'false'`, defaulting to `true` locally). |
| [frontend/src/features/planner/voice/useConversationCoordinator.ts](../../frontend/src/features/planner/voice/useConversationCoordinator.ts) | Adds `voiceEnabled` option (default `true`) so hosted mode skips microphone capture and Kokoro TTS playback while keeping typed turns unchanged. |
| [frontend/src/features/assistant/AssistantPage.tsx](../../frontend/src/features/assistant/AssistantPage.tsx) | Uses `isVoiceEnabled()` to default the typed composer open, skip mic auto-start, and omit mic/speaker/replay-voice controls when `VITE_VOICE_ENABLED=false`. |
| [frontend/.env.example](../../frontend/.env.example) | Documents `VITE_VOICE_ENABLED`. |
| [backend/tests/test_deployment_config.py](../../backend/tests/test_deployment_config.py) | Unit tests for Neon URL normalization and `vercel.json` routing order. |
| [README.md](../../README.md), [SETUP.md](../../SETUP.md) | Updated documentation and fixed relative `SETUP.md` link. |

---

## 3. Deployment Architecture & Routing

- **Single Vercel Project (Hobby Free)**:
  - **Frontend (`frontend/`)**: Built with Vite (`npm run build` -> `dist/`), served at `https://<your-app>.vercel.app`. Uses relative `/api/...` paths so all API requests stay same-origin (preserving `bw_session` and `bw_csrf` cookies and CSRF origin validation).
  - **Backend (`backend/`)**: FastAPI `app/main.py` running on Vercel Python 3.14 serverless functions.
  - **Rewrites**: `/api/(.*)`, `/api`, `/health`, `/health/(.*)` → `backend` service (preserving `/api/v1/...` prefixes); `/(.*)` → `frontend` service (`frontend/vercel.json` handles SPA fallback).
- **Database (Neon Free)**:
  - Runtime uses Neon's **pooled** connection string (`-pooler` hostname, PgBouncer transaction mode, compatible with `psycopg3` protocol-level prepared statements).
  - Migrations use Neon's **direct** (unpooled) connection string via `DIRECT_DATABASE_URL`.

---

## 4. Vercel Dashboard Settings (Hobby Free)

1. Import the private repository in Vercel (**Hobby** plan).
2. **Root Directory**: Leave as `.` (repository root, where `vercel.json` lives).
3. **Framework Preset**: `Other` (Vercel `services` in `vercel.json` configures `vite` for `frontend/` and Python FastAPI for `backend/`).
4. **Environment Variables** (set in Vercel Project Settings → Environment Variables, **never** commit values):

| Variable | Scope | Value / Notes |
| :--- | :--- | :--- |
| `APP_ENV` | Production | `production` |
| `PASSWORD_MIN_LENGTH` | Production | `15` (required by `check_production_safety`) |
| `SECRET_KEY` | Production | Strong random 32+ char secret (must not be the dev default) |
| `COOKIE_SECURE` | Production | `true` |
| `COOKIE_SAMESITE` | Production | `lax` |
| `FRONTEND_ORIGIN` | Production | `https://<your-vercel-domain>.vercel.app` (no trailing slash) |
| `DATABASE_URL` | Production | Neon **pooled** (`-pooler`) connection string with `?sslmode=require` |
| `LLM_PROVIDER` | Production | `gemini` |
| `AI_INTERPRETATION_ENABLED` | Production | `true` |
| `GEMINI_ENABLED` | Production | `true` |
| `GEMINI_MODEL` | Production | `gemini-3.8-flash` |
| `GEMINI_API_KEY` | Production | Your private Google AI Studio API key |
| `GEMINI_THINKING_LEVEL` | Production | `low` |
| `MOONSHINE_ENABLED` | Production | `false` |
| `KOKORO_ENABLED` | Production | `false` |
| `RETENTION_CLEANUP_ENABLED` | Production | `false` (see Section 8 on serverless background loops) |
| `VITE_VOICE_ENABLED` | Production | `false` (omits hosted voice controls; no secret) |

---

## 5. Neon Setup & Exact Migration Commands

1. Create a new **Neon Free** project (PostgreSQL 16).
2. Copy both connection strings from the Neon dashboard:
   - **Pooled** (`-pooler` in hostname) → set as `DATABASE_URL` in Vercel.
   - **Direct** (no `-pooler` in hostname) → use locally in your terminal only for migrations.
3. Run Alembic migrations against the new Neon database from `backend/` (without printing credentials):
   ```bash
   cd backend
   source .venv/bin/activate
   export DIRECT_DATABASE_URL='<your-neon-direct-url>'
   alembic heads
   alembic current
   alembic upgrade head
   alembic current
   unset DIRECT_DATABASE_URL
   ```
   Expected head revision: `d4e5f6a7b8c9 (head)`.

---

## 6. How Hosted Voice Is Disabled (While Local Remains Intact)

- **Hosted**: `VITE_VOICE_ENABLED=false` in Vercel disables mic auto-start, opens the typed composer by default, skips `transcribeAudio`/`synthesizeSpeech` calls, and hides mic/speaker/replay-voice buttons. `MOONSHINE_ENABLED=false` and `KOKORO_ENABLED=false` keep backend voice endpoints disabled without affecting startup or `/health`.
- **Local**: `VITE_VOICE_ENABLED` is unset (defaults to `true`), and `MOONSHINE_ENABLED=true` / `KOKORO_ENABLED=true` in `backend/.env` preserve all local Moonshine STT and Kokoro TTS behavior unchanged.

---

## 7. Verification Performed & Results

### Local / Mocked Checks (Passed after final edits)
- `backend/.venv/bin/pytest backend/tests/test_deployment_config.py backend/tests/test_gemini_adapter.py backend/tests/test_ai_interpretation.py backend/tests/test_crud_semantics_and_guards.py backend/tests/test_assistant_api.py backend/tests/test_iteration6_phase6a_integration.py -q` → **68 passed**.
- `backend/.venv/bin/ruff check backend/app/core/database.py backend/alembic/env.py backend/tests/test_deployment_config.py` → **All checks passed**.
- `cd frontend && npm run lint && npm run build` → **0 warnings, 0 errors**, Vite production build succeeded (`dist/`).
- `cd backend && .venv/bin/alembic heads` → `d4e5f6a7b8c9 (head)`.

### Live / Hosted Checks (Pending Authorization & Hosting)
- **Live Gemini status**: In earlier local testing (`cd backend && .venv/bin/python -m tests.smoke_gemini`), `GEMINI_API_KEY` authenticated and reached Google's API, but `gemini-3.8-flash` returned `503`/`504` (`PROVIDER_UNAVAILABLE`). Re-verify live Gemini readiness before submission.
- **Hosted end-to-end checklist** (run against the real `https://<your-app>.vercel.app` URL after deploying):
  1. Register/login (`PASSWORD_MIN_LENGTH=15` in production)
  2. Create activity at explicit local time → approve once → read back
  3. Move same activity to another date/time → verify same ID & preserved fields
  4. Cancel activity → verify cancelled state
  5. Outdoor request → verify compact AQI disclosure
  6. Refresh a nested route (e.g. `/assistant`)
  7. Log out → confirm protected routes return `401`

---

## 8. Free-Plan Limitations & Known Incompatibilities

1. **Per-Instance Rate Limits / Daily Budget**: `AIAdmissionGuard` (`backend/app/ai/guardrails.py`) uses in-memory counters; on Vercel serverless functions, limits are enforced per-instance rather than globally across concurrent instances.
2. **Background Retention Worker**: `retention_worker.py` runs an hourly `asyncio` loop in `lifespan`, which cannot persist in serverless functions (and Vercel Hobby Free limits Cron Jobs to once per day). Set `RETENTION_CLEANUP_ENABLED=false` in Vercel and run `python -m app.cli.retention` manually if needed.
3. **Neon Free Scale-to-Zero & Quotas**: Computes sleep after 5 minutes of inactivity (1–2s cold wake-up; `connect_timeout=10` is configured) and suspend if 100 CU-hours/month or 1 GB storage is exceeded.
4. **Vercel Hobby Free Limits**: 300s max function duration (Gemini total timeout is 24s), 4.5 MB request/response body cap, 250 MB uncompressed function bundle limit.

---

## 9. User Action Checklist

1. Create a **Neon Free** project and copy the **pooled** and **direct** connection strings.
2. Run `alembic upgrade head` against Neon using `DIRECT_DATABASE_URL` (Section 5).
3. Push `deploy/vercel` to GitHub when ready (`git push -u origin deploy/vercel`).
4. Create a **Vercel Hobby** project from the repo, configure the Environment Variables in Section 4, and deploy.
5. Run the 7-step synthetic end-to-end verification on the live Vercel URL.

---

## 10. Rollback Instructions (Zero Data Loss)

- **Code/Config Rollback**: Switch back to `main` (`git checkout main`) or revert the deployment commit on `deploy/vercel`. In Vercel, redeploy the previous working deployment from the Deployments tab.
- **Database Safety**: Rolling back `vercel.json` or Vercel deployments does **not** drop tables or erase records in Neon.
