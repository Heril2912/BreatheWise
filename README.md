# BreatheWise

Respiratory wellness planning and environmental air quality intelligence.

---

## Prerequisites and Observed Runtime Versions

- **OS**: macOS (arm64)
- **Python**: 3.14.6 (`python3`)
- **Node.js**: v24.18.1
- **npm**: 11.16.0
- **Git**: 2.54.0
- **Docker Engine**: 29.6.2
- **Docker Compose**: v5.3.1
- **PostgreSQL (Container)**: postgres:16-alpine via Docker Compose

> **Note on Virtual Environments**: Each developer's computer creates its own isolated `backend/.venv` using its local Python interpreter. Virtual environments are strictly excluded from source control.
>
> **Note on Database Setup**: Initial PostgreSQL database administration and schema migrations are separate setup steps. Database contents are stored locally on each developer's machine and are not synchronized by Git. A team member or secondary environment can use native PostgreSQL 16 or Docker Compose with the same schema and machine-specific `.env` configuration.
>
> **Note on Cross-Platform Compatibility**: Dependency pins were resolved on macOS arm64; Windows-specific pins are deferred.

---

## Daily Startup Workflow

Run the services in separate terminal windows from the repository root:

### Terminal 1: Database
```bash
docker compose up -d postgres
```

### Terminal 2: Backend API
```bash
cd backend
source .venv/bin/activate
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Terminal 3: Frontend Client
```bash
cd frontend
npm run dev
```

---

## Daily Shutdown Workflow

1. Press `Ctrl+C` in the frontend and backend terminal windows.
2. In the backend terminal, optionally deactivate the Python virtual environment:
   ```bash
   deactivate
   ```
3. In the repository root, stop the database container while preserving all database data:
   ```bash
   docker compose stop
   ```

> **Important on Docker Volumes**:
> - Docker Desktop must be running before issuing Compose commands.
> - `docker compose stop` pauses the container and preserves the database volume.
> - `docker compose down` stops containers and networks but also retains named volumes by default.
> - **Never run `docker compose down -v`** in local development, as the `-v` flag deletes the named database volume and destroys all local data.
> - Database initialization environment variables (`POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`) apply only when the data directory is first created and empty. Changing passwords in `.env` later will not alter existing database credentials.

---

## First-Time Setup Instructions

### 1. Environment Configuration

Copy the example configuration files and set secure local values:

```bash
# Root Compose environment
cp .env.example .env

# Backend environment
cp backend/.env.example backend/.env

# Frontend environment
cp frontend/.env.example frontend/.env.local
```

Ensure the credentials in `backend/.env` match those configured in root `.env`. Keep `.env` and `.env.local` files confidential; never commit them to Git.

### 2. Backend Virtual Environment & Installation

#### macOS / Linux
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
cd ..
```

#### Windows (PowerShell) *(Untested in primary CI)*
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
cd ..
```

### 3. Database Schema Migrations

Ensure PostgreSQL is running (either via `docker compose up -d postgres` or your local PostgreSQL server specified via `DATABASE_URL`), then apply Alembic migrations:

```bash
cd backend
# With virtual environment activated:
alembic upgrade head
cd ..
```

### 4. Frontend Installation

```bash
cd frontend
npm ci
cd ..
```

---

## Alternative: Native PostgreSQL (without Docker)

If you prefer running PostgreSQL natively rather than using Docker:
1. Ensure PostgreSQL 16+ is running locally.
2. Create the database and user:
   ```sql
   CREATE USER breathewise_user WITH PASSWORD 'root1234';
   CREATE DATABASE breathewise OWNER breathewise_user;
   ```
3. Update `backend/.env` with your native connection string:
   ```bash
   DATABASE_URL=postgresql+psycopg://breathewise_user:root1234@localhost:5432/breathewise
   ```
4. Run migrations: `cd backend && alembic upgrade head`.

---

## Running Automated Verification & Tests

### Backend Unit & Integration Tests
```bash
cd backend
source .venv/bin/activate
pytest -v
ruff check .
ruff format --check .
```

### Frontend Typecheck, Lint & Production Build
```bash
cd frontend
npm run lint
npm run build
```

---

## Service URLs

- **Frontend Application**: [http://localhost:5173](http://localhost:5173)
- **Backend API Docs (Swagger UI)**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **API Liveness Probe**: [http://localhost:8000/health](http://localhost:8000/health)
- **API Database Connection Health**: [http://localhost:8000/health/db](http://localhost:8000/health/db)

---

## Architecture & Decision Record

See [docs/decisions/0001_initial_development_foundation.md](docs/decisions/0001_initial_development_foundation.md) for architectural records regarding Docker Compose PostgreSQL 16 Alpine, native frontend/backend execution, and dependency management decisions.

## Third-Party Attributions

- **Speaking Orb** (`frontend/src/vendor/speaking-orb/speaking-orb.js`): Copyright (c) 2026 Ship Notes, licensed under the MIT License ([LICENSE.txt](frontend/src/vendor/speaking-orb/LICENSE.txt)).
