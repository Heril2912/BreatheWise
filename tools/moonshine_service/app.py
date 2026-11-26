"""
FastAPI application for private Moonshine Medium Streaming STT service.
Listens on 127.0.0.1:8178.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile, status

try:
    from moonshine_service.config import settings
    from moonshine_service.engine import InvalidAudioError, engine
    from moonshine_service.schemas import HealthResponse, ReadyResponse, TranscriptResponse
except ImportError:
    from tools.moonshine_service.config import settings
    from tools.moonshine_service.engine import InvalidAudioError, engine
    from tools.moonshine_service.schemas import HealthResponse, ReadyResponse, TranscriptResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("moonshine_service")

_inference_lock = asyncio.Lock()
_waiting_semaphore = asyncio.Semaphore(settings.MAX_WAITING_REQUESTS)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Moonshine STT service starting up...")
    loop = asyncio.get_running_loop()
    try:
        await loop.run_in_executor(None, engine.initialize)
        logger.info(
            "Moonshine STT service ready on %s:%d.",
            settings.HOST,
            settings.PORT,
        )
    except Exception as exc:
        logger.critical("Moonshine STT service failed to initialize: %s", exc)
    yield
    logger.info("Moonshine STT service shutting down...")
    await loop.run_in_executor(None, engine.shutdown)


app = FastAPI(
    title="BreatheWise Private Moonshine STT Service",
    description="Loopback-only speech-to-text service using Moonshine Medium Streaming (en).",
    version="0.1.0",
    lifespan=lifespan,
)


def verify_service_token(authorization: str | None = Header(default=None)) -> None:
    if not settings.SERVICE_TOKEN:
        return
    expected = f"Bearer {settings.SERVICE_TOKEN}"
    if not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Invalid or missing service token."},
        )


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/ready", response_model=ReadyResponse)
async def ready() -> ReadyResponse:
    if not engine.is_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "SPEECH_PROVIDER_UNAVAILABLE", "message": "Moonshine model is not loaded."},
        )
    return ReadyResponse(
        ready=True,
        model_arch="medium-streaming",
        language=settings.LANGUAGE,
        model_dir=str(settings.MODEL_DIR),
        execution_provider=engine.execution_provider,
    )


@app.post("/transcribe", response_model=TranscriptResponse)
async def transcribe(
    file: UploadFile = File(...),
    x_request_id: str | None = Header(default=None),
    _: None = Depends(verify_service_token),
) -> TranscriptResponse:
    request_id = x_request_id or uuid.uuid4().hex

    if not engine.is_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "SPEECH_PROVIDER_UNAVAILABLE", "message": "Moonshine model is not ready."},
        )

    # Read bounded upload
    raw_bytes = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail={
                "code": "AUDIO_TOO_LARGE",
                "message": f"Upload exceeds maximum {settings.MAX_UPLOAD_BYTES} bytes.",
            },
        )

    # Bounded admission
    if _waiting_semaphore.locked():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "SPEECH_PROVIDER_BUSY", "message": "STT service is busy. Retry shortly."},
        )

    async with _waiting_semaphore:
        async with _inference_lock:
            loop = asyncio.get_running_loop()
            try:
                result = await asyncio.wait_for(
                    loop.run_in_executor(None, engine.transcribe_wav_bytes, raw_bytes, request_id),
                    timeout=settings.TRANSCRIBE_TIMEOUT_SECONDS,
                )
                return result
            except InvalidAudioError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={"code": exc.code, "message": exc.message},
                )
            except asyncio.TimeoutError:
                logger.warning("Transcription timed out for request_id=%s", request_id)
                raise HTTPException(
                    status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                    detail={"code": "SPEECH_PROVIDER_TIMEOUT", "message": "Transcription timed out."},
                )
            except Exception as exc:
                logger.exception("Internal transcription error for request_id=%s: %s", request_id, exc)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail={"code": "SPEECH_PROVIDER_ERROR", "message": "Internal transcription failure."},
                )
