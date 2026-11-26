# BreatheWise Phase 8F.2 Handoff: Acceptance & Closure

## 1. Acceptance Summary
| Area | Evidence Type | Result | Remaining Blocker |
| --- | --- | --- | --- |
| Moonshine STT service & adapter | Deterministic (`pytest`) | **Passed** (5/5) | Live microphone walkthrough |
| Four-family CRUD contracts | Deterministic (`pytest`) | **Passed** (13/13) | Live LM Studio + PostgreSQL |
| Context snapshot & duplicate helper | Deterministic (`pytest`) | **Passed** (3/3) | Live PostgreSQL |
| Transactional CRUD boundaries | Deterministic (`pytest`) | **Passed** (2/2) | Live PostgreSQL + LM Studio |
| Travel classification & consent | Deterministic (`pytest`) | **Passed** (8/8) | `alembic upgrade head` on PostgreSQL |
| Frontend build & lint | Deterministic (`tsc`, `vite`, `oxlint`) | **Passed** (0 errors) | 390px/1440px live browser check |

## 2. Verified Startup Commands
- **PostgreSQL**: Ensure local PostgreSQL is running on `127.0.0.1:5432`, then run `cd backend && .venv/bin/alembic upgrade head`.
- **Backend**: `cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000`
- **Frontend**: `cd frontend && npm run dev`
- **STT (Moonshine)**: `./tools/bw-stt` (or `bw-stt`)
- **TTS (Kokoro)**: `bw-tts`
