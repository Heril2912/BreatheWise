# BreatheWise — Complete Setup Guide (From Scratch)

This guide covers everything needed to set up and run **BreatheWise** from scratch on a fresh machine using **PostgreSQL 16**, **FastAPI**, **React/Vite**, **Google Gemini Developer API**, and local **Moonshine STT / Kokoro TTS** speech services.

---

## 1. Prerequisites

- **Git** (2.x+)
- **Python** 3.14+ (`python3`)
- **Node.js** 20+ (v24+ recommended) and **npm**
- **Docker Desktop** (for PostgreSQL 16 via Docker Compose) **or** a native **PostgreSQL 16+** installation
- **ffmpeg / ffprobe** (required by the backend audio pipeline for voice transcription)
- A **Google AI Studio** account for a Gemini API key

---

## 2. Clone the Repository

```bash
git clone <your-repo-url>
cd BreatheWise
```

---

## 3. Environment Configuration

Copy the tracked example files to create your local ignored `.env` files:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

> **Security**: Never commit `.env`, `backend/.env`, or `frontend/.env.local` to Git. Never place `GEMINI_API_KEY` in `frontend/.env.local` or any `VITE_` variable.

### Configure PostgreSQL Credentials
Ensure the database credentials in `.env` and `backend/.env` match:
- `DB_HOST=localhost`
- `DB_PORT=5432`
- `DB_NAME=breathewise`
- `DB_USER=breathewise_user`
- `DB_PASSWORD=<your_db_password>`
- `DATABASE_URL=postgresql+psycopg://breathewise_user:<your_db_password>@localhost:5432/breathewise`

### Configure Gemini Developer API Key
1. Open [Google AI Studio API Keys](https://aistudio.google.com/apikey), create or select a dedicated BreatheWise project, and create an API key (keep it restricted to the Gemini API).
2. For real household data, prefer a billing-enabled project (unpaid/free-tier usage may be used for product improvement under Google's terms; paid-service terms differ but are not a zero-retention guarantee).
3. Add your key privately to `backend/.env`:
   ```dotenv
   LLM_PROVIDER=gemini
   AI_INTERPRETATION_ENABLED=true
   GEMINI_ENABLED=true
   GEMINI_MODEL=gemini-3.8-flash
   GEMINI_API_KEY=<your_private_gemini_api_key>
   GEMINI_THINKING_LEVEL=low
   ```
4. **Key rotation**: Replace `GEMINI_API_KEY` in `backend/.env` (or your host's backend secret manager), restart the backend, and revoke the old key in Google AI Studio.
5. **Kill-switch**: Set `AI_INTERPRETATION_ENABLED=false` in `backend/.env` and restart the backend to disable AI inference without affecting manual planner workflows.

---

## 4. Database Setup & Migrations

### Option A: Docker Compose (Recommended)
```bash
docker compose up -d postgres
```

### Option B: Native PostgreSQL 16+
Ensure PostgreSQL is running locally, then create the database user and database:
```sql
CREATE USER breathewise_user WITH PASSWORD 'root1234';
CREATE DATABASE breathewise OWNER breathewise_user;
```
Update `DATABASE_URL` in `backend/.env` to match.

---

## 5. Backend Setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
```

Apply Alembic database migrations:
```bash
alembic upgrade head
cd ..
```

---

## 6. Frontend Setup

```bash
cd frontend
npm ci
cd ..
```

---

## 7. Local Speech Services (Optional for Voice Input/Output)

BreatheWise keeps speech-to-text (**Moonshine**) and text-to-speech (**Kokoro**) local:
- `tools/moonshine_service/` — local Moonshine STT service (`http://127.0.0.1:8178`)
- `tools/kokoro_service/` — local Kokoro TTS service (`http://127.0.0.1:7861`)
- `tools/bw-stt` — helper launcher for local STT

Follow the setup instructions inside `tools/moonshine_service/` and `tools/kokoro_service/` if you want voice transcription and spoken replies. Text chat and manual planning work without them.

---

## 8. Running the Application

Open separate terminals from the repository root:

1. **Database** (if using Docker Compose):
   ```bash
   docker compose up -d postgres
   ```
2. **Backend API**:
   ```bash
   cd backend
   source .venv/bin/activate
   python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
3. **Frontend Client**:
   ```bash
   cd frontend
   npm run dev
   ```

Service URLs:
- **Frontend**: http://localhost:5173
- **Backend API Docs**: http://localhost:8000/docs
- **Liveness Probe**: http://localhost:8000/health
- **DB Health Probe**: http://localhost:8000/health/db

---

## 9. Verification & Tests

### Live Gemini Smoke Check
```bash
cd backend
source .venv/bin/activate
python -m tests.smoke_gemini
```

### Backend Tests & Linting
```bash
cd backend
source .venv/bin/activate
pytest -v
ruff check .
ruff format --check .
```

### Frontend Lint & Production Build
```bash
cd frontend
npm run lint
npm run build
```

---

## 10. Daily Shutdown & Data Safety

1. Press `Ctrl+C` in the frontend and backend terminals.
2. Pause the database container while preserving all data:
   ```bash
   docker compose stop
   ```
> **Never run `docker compose down -v`** in local development—`-v` deletes the named PostgreSQL volume and destroys local data.
