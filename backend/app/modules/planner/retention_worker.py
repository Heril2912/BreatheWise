"""
Background retention cleanup worker and scheduler integration (Phase 3D.2).

Provides:
- Non-blocking startup catch-up run.
- Periodic interval execution offloaded to worker threads via asyncio.to_thread.
- Fresh database session per iteration.
- Process-level run lock (prevents overlapping runs within the same backend instance).
- Database-level row locking with SKIP LOCKED (protects concurrent multi-worker instances).
- Graceful shutdown upon server termination.
- Automatic recovery on next schedule after any caught exception.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.core.config import settings
from app.core.database import SessionLocal
from app.modules.planner.retention_service import (
    RetentionCleanupService,
    RetentionCleanupStats,
)

logger = logging.getLogger(__name__)

# Module-level task handle and process-level execution lock
_cleanup_task: asyncio.Task[None] | None = None
_run_lock = asyncio.Lock()


def run_cleanup_iteration(
    batch_size: int | None = None,
    max_total: int | None = None,
) -> RetentionCleanupStats:
    """
    Executes a single synchronous retention cleanup run in a dedicated DB session.
    Safe for execution inside a thread pool worker.
    """
    b_size = batch_size or settings.RETENTION_CLEANUP_BATCH_SIZE
    m_total = max_total or settings.RETENTION_CLEANUP_MAX_TOTAL

    db = SessionLocal()
    try:
        stats = RetentionCleanupService.purge_eligible_activities(
            db=db,
            batch_size=b_size,
            max_total=m_total,
        )
        if stats.purged_activities_count > 0:
            logger.info(
                "Retention cleanup completed: purged %d activities, %d progress reports, %d events, %d proposals sanitized",
                stats.purged_activities_count,
                stats.purged_progress_reports_count,
                stats.purged_activity_events_count,
                stats.cleaned_proposals_count,
            )
        else:
            logger.debug("Retention cleanup iteration ran: 0 eligible items found.")
        return stats
    except Exception as exc:
        logger.error("Error during retention cleanup execution: %s", exc, exc_info=True)
        return RetentionCleanupStats(
            dry_run=False,
            errors=[str(exc)],
        )
    finally:
        db.close()


async def _retention_worker_loop() -> None:
    """Async background loop executing startup catch-up and periodic cleanup."""
    logger.info(
        "Retention background cleanup worker started (interval=%ds, batch_size=%d, max_total=%d)",
        settings.RETENTION_CLEANUP_INTERVAL_SECONDS,
        settings.RETENTION_CLEANUP_BATCH_SIZE,
        settings.RETENTION_CLEANUP_MAX_TOTAL,
    )

    # 1. Bounded startup catch-up run (non-blocking)
    try:
        async with _run_lock:
            await asyncio.to_thread(run_cleanup_iteration)
    except asyncio.CancelledError:
        logger.info("Retention worker cancelled during startup run.")
        raise
    except Exception as exc:
        logger.warning("Startup retention cleanup encountered an error: %s", exc)

    # 2. Periodic loop
    while True:
        try:
            await asyncio.sleep(settings.RETENTION_CLEANUP_INTERVAL_SECONDS)
            if _run_lock.locked():
                logger.warning("Retention cleanup run skipped: previous iteration still in progress.")
                continue

            async with _run_lock:
                await asyncio.to_thread(run_cleanup_iteration)
        except asyncio.CancelledError:
            logger.info("Retention worker received stop signal.")
            break
        except Exception as exc:
            logger.error("Unhandled error in retention cleanup loop: %s. Will retry on next scheduled interval.", exc)


def start_retention_worker() -> None:
    """Starts the background retention task if enabled in configuration."""
    global _cleanup_task
    if not settings.RETENTION_CLEANUP_ENABLED:
        logger.info("Retention cleanup scheduler is disabled via configuration.")
        return

    if _cleanup_task is None or _cleanup_task.done():
        _cleanup_task = asyncio.create_task(_retention_worker_loop())


async def stop_retention_worker() -> None:
    """Gracefully cancels and awaits the background retention task."""
    global _cleanup_task
    if _cleanup_task and not _cleanup_task.done():
        _cleanup_task.cancel()
        try:
            await _cleanup_task
        except asyncio.CancelledError:
            pass
        finally:
            _cleanup_task = None
            logger.info("Retention background cleanup worker stopped cleanly.")
