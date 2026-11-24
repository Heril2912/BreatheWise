"""
FastAPI application for private Kokoro TTS service.
Listens on 127.0.0.1:7861.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import uuid

from fastapi import Depends, FastAPI, HTTPException, Header, Response, status
from fastapi.responses import JSONResponse

try:
    from kokoro_service.config import settings
    from kokoro_service.engine import engine
    from kokoro_service.schemas import HealthResponse, SynthesizeRequest
except ImportError:
    from tools.kokoro_service.config import settings
    from tools.kokoro_service.engine import engine
    from tools.kokoro_service.schemas import HealthResponse, SynthesizeRequest

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("kokoro_service")

# Single synthesis lock ensuring exactly one synthesis runs on Kokoro CPU at any given time
# and a bounded semaphore to reject excess callers with 503 Busy.
_synthesis_lock = asyncio.Lock()
_waiting_semaphore = asyncio.Semaphore(settings.MAX_WAITING_REQUESTS)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Service lifespan: initializes single KPipeline on dedicated worker thread.
    """
    logger.info("Kokoro service starting up. Loading model into memory...")
    loop = asyncio.get_running_loop()
    try:
        await loop.run_in_executor(None, engine.initialize)
        logger.info("Kokoro service is ready for synthesis on %s:%d.", settings.HOST, settings.PORT)
    except Exception as exc:
        logger.critical("Kokoro service failed to initialize model: %s", exc)
        # Service starts but readiness check will return 503
    yield
    logger.info("Kokoro service shutting down.")


app = FastAPI(
    title="BreatheWise Private Kokoro TTS Service",
    description="Loopback-only text-to-speech service using local Kokoro-82M.",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None,  # Disabled for private loopback service
    redoc_url=None,
    openapi_url=None,
)


def verify_service_token(authorization: str | None = Header(default=None)) -> None:
    """
    Verifies private service Bearer token if configured.
    Uses constant-time comparison.
    """
    if not settings.SERVICE_TOKEN:
        return

    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header.",
        )

    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header scheme. Expected 'Bearer <token>'.",
        )

    provided_token = parts[1].strip()
    if not hmac.compare_digest(provided_token, settings.SERVICE_TOKEN):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid service token.",
        )


@app.get("/health", response_model=HealthResponse, tags=["Monitoring"])
def health_check() -> HealthResponse:
    """
    Liveness check: process is alive and responding.
    """
    return HealthResponse(
        status="ok",
        model_loaded=engine.is_ready,
    )


@app.get("/ready", response_model=HealthResponse, tags=["Monitoring"])
def readiness_check() -> JSONResponse:
    """
    Readiness check: returns 200 OK only when KPipeline is loaded and ready to synthesize.
    Returns 503 Service Unavailable if uninitialized or failed.
    """
    if not engine.is_ready:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unavailable",
                "service": "kokoro-tts",
                "model_loaded": False,
                "error": engine._initialization_error or "Model is loading or uninitialized.",
            },
        )
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            "status": "ready",
            "service": "kokoro-tts",
            "model_loaded": True,
        },
    )


@app.post(
    "/synthesize",
    responses={
        200: {"content": {"audio/wav": {}}},
        400: {"description": "Invalid input text, voice, or bounds."},
        401: {"description": "Unauthorized service token."},
        503: {"description": "Service busy or model uninitialized."},
    },
    tags=["Synthesis"],
)
async def synthesize_speech(
    payload: SynthesizeRequest,
    _: None = Depends(verify_service_token),
) -> Response:
    """
    Synthesizes speech from bounded text input.
    Returns audio/wav bytes with response metadata headers.
    """
    req_id = payload.request_id or f"tts-{uuid.uuid4().hex[:12]}"

    if not engine.is_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="TTS model is not ready.",
        )

    # Fast admission check with bounded waiting queue
    # Check if semaphore is locked (capacity reached)
    if _waiting_semaphore.locked():
        logger.warning("[%s] Synthesis capacity exceeded (queue full).", req_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="TTS service is currently at maximum capacity. Please retry shortly.",
        )

    await _waiting_semaphore.acquire()

    loop = asyncio.get_running_loop()
    try:
        # Await the single active synthesis lock within the timeout budget
        try:
            await asyncio.wait_for(
                _synthesis_lock.acquire(),
                timeout=settings.SYNTHESIS_TIMEOUT_SECONDS,
            )
        except asyncio.TimeoutError:
            logger.warning("[%s] Timed out waiting for synthesis lock.", req_id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Timed out waiting for synthesis slot.",
            )

        try:
            logger.info(
                "[%s] Synthesizing speech (voice: %s, speed: %.2f, length: %d chars)...",
                req_id,
                payload.voice,
                payload.speed,
                len(payload.text),
            )
            # Run CPU-bound synthesis in executor.
            # Even if HTTP client aborts, the thread continues safely to completion
            # and only releases _synthesis_lock when finished.
            wav_bytes, duration_sec, sample_rate = await loop.run_in_executor(
                None,
                engine.synthesize_wav,
                payload.text,
                payload.voice,
                payload.speed,
            )
        except ValueError as val_err:
            logger.warning("[%s] Validation error during synthesis: %s", req_id, val_err)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(val_err),
            )
        except Exception as exc:
            logger.error("[%s] Unexpected error during synthesis: %s", req_id, exc, exc_info=True)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Speech synthesis encountered an internal error.",
            )
        finally:
            _synthesis_lock.release()

    finally:
        _waiting_semaphore.release()

    headers = {
        "Content-Type": "audio/wav",
        "X-Request-Id": req_id,
        "X-Audio-Duration": f"{duration_sec:.2f}",
        "X-Sample-Rate": str(sample_rate),
        "X-Content-Duration": f"{duration_sec:.2f}",
    }

    return Response(
        content=wav_bytes,
        media_type="audio/wav",
        headers=headers,
    )
