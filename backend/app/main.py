import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.ai.audio import cleanup_stale_temp_dirs
from app.ai.router import close_interpretation_service
from app.ai.router import router as assistant_router
from app.core.config import settings
from app.core.database import engine
from app.modules.households.router import router as household_router
from app.modules.identity.router import router as auth_router
from app.modules.journeys.router import router as journeys_router
from app.modules.planner.retention_worker import (
    start_retention_worker,
    stop_retention_worker,
)
from app.modules.planner.router import router as planner_router

logger = logging.getLogger(__name__)
_app_logger = logging.getLogger("app")
if not _app_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(levelname)s:%(name)s: %(message)s"))
    _app_logger.addHandler(_handler)
    _app_logger.setLevel(logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Launch non-blocking background retention cleanup worker
    start_retention_worker()
    # Startup: Bounded recovery/cleanup of stale transcription temp directories
    # Only run when local Moonshine STT is enabled (skipped in hosted voice-disabled mode)
    if settings.MOONSHINE_ENABLED:
        try:
            cleaned_dirs = cleanup_stale_temp_dirs()
            if cleaned_dirs > 0:
                logger.info("Cleaned %d stale transcription temp dirs", cleaned_dirs)
        except Exception as exc:
            logger.warning(
                "Stale transcription temp cleanup error on startup: %s", exc
            )
    try:
        yield
    finally:
        # Shutdown: Gracefully stop background worker and close AI provider client
        await stop_retention_worker()
        await close_interpretation_service()


app = FastAPI(title="BreatheWise API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_ORIGIN, "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(household_router)
app.include_router(planner_router)
app.include_router(assistant_router)
app.include_router(journeys_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/health/db")
def db_health_check():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok"}
    except SQLAlchemyError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "message": "Database is unavailable"},
        )
