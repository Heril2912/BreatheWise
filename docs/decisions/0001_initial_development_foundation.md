# ADR 0001: Initial Development Foundation

## Status
Accepted

## Context
BreatheWise requires an initial development scaffold and runtime dependency environment on macOS for both the frontend (React + TypeScript) and backend (FastAPI + PostgreSQL).

## Decisions
1. **PostgreSQL Execution via Docker Compose**:
   - PostgreSQL 16 Alpine (`postgres:16-alpine`) runs isolated inside Docker Compose published only to `127.0.0.1:5432`.
   - Data persists across container restarts in a named Docker volume (`postgres_data`).
   - This decision supersedes earlier assumptions regarding uncontainerized native PostgreSQL installations.

2. **Native Host Execution for Application Services**:
   - The Python FastAPI backend and React Vite frontend run directly on the macOS host environment for optimal developer experience, hot module reloading, and direct debugging.

3. **Backend Python Environment**:
   - Python's standard `venv` and standard `pip` with `pip-tools` are used for virtual environment isolation and lockfile management (`requirements.txt` and `requirements-dev.txt`).
   - Use of `uv` is explicitly avoided to preserve standard toolchain compatibility across the team.
   - Pinned on Python 3.14 (macOS arm64).

4. **Frontend Environment**:
   - React 19 + TypeScript + Vite, styled using vanilla CSS, managed through `npm` with a pinned `package-lock.json`.
   - No external CSS frameworks (such as Tailwind) or heavy state/routing libraries are added at this foundational phase.

5. **Agent Rules**:
   - Paused Antigravity instruction packs and automatically discovered agent-rule files remain inactive.
