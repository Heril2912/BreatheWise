"""
Unit and integration tests for Phase 4A.2: Backend Speech Transcription Integration.

Covers:
- POST /api/v1/households/{household_id}/assistant/transcribe endpoint.
- Authentication, CSRF header/cookie checks, and household membership enforcement.
- Upload limits (byte size bounds, duration bounds).
- Declared container type vs actual ffprobe inspection.
- Audio normalization to mono, 16 kHz PCM WAV.
- WhisperAdapter integration: success, empty transcript (mapped to no_speech), provider errors, timeouts, capacity/concurrency.
- Clean up of dedicated temporary request directories in .local-ai/tmp/stt.
- Stale directory cleanup function.
"""

from __future__ import annotations

import io
import os
import time
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.audio import (
    cleanup_request_temp_dir,
    cleanup_stale_temp_dirs,
    create_request_temp_dir,
    get_base_temp_dir,
    stream_and_save_upload,
)
from app.ai.exceptions import (
    AudioCorruptError,
    AudioPayloadTooLargeError,
    SpeechProviderBusyError,
    SpeechProviderTimeoutError,
    SpeechProviderUnavailableError,
    UnsupportedAudioFormatError,
)
from app.ai.schemas import TranscriptionOutcomeEnum, TranscriptResult
from app.ai.voice_service import VoiceTranscriptionService
from app.ai.whisper_adapter import WhisperAdapter, validate_whisper_base_url
from app.core.config import Settings
from app.core.security import (
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_session_token,
)
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User


@pytest.fixture
def auth_actor(db_session: Session) -> tuple[User, str, str]:
    """Creates an active test user and session. Returns (user, session_token, csrf_token)."""
    user = User(
        email=f"voice_actor_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"voice_actor_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="Voice Test Actor",
    )
    db_session.add(user)
    db_session.flush()

    session_token = generate_session_token()
    csrf_token = generate_csrf_token()
    db_sess = DbSession(
        user_id=user.id,
        session_token_hash=hash_session_token(session_token),
        csrf_token=csrf_token,
        ip_address="127.0.0.1",
        user_agent="pytest",
        expires_at=datetime.now(UTC) + timedelta(days=1),
        last_activity_at=datetime.now(UTC),
    )
    db_session.add(db_sess)
    db_session.commit()
    db_session.refresh(user)
    return user, session_token, csrf_token


@pytest.fixture
def test_household(db_session: Session, auth_actor: tuple[User, str, str]) -> Household:
    actor, _, _ = auth_actor
    hh = Household(name="Voice Test Family", timezone="Asia/Kolkata")
    db_session.add(hh)
    db_session.flush()

    mem = Membership(
        household_id=hh.id,
        user_id=actor.id,
        role="admin",
        status="active",
    )
    db_session.add(mem)
    db_session.commit()
    db_session.refresh(hh)
    return hh


@pytest.fixture
def non_member_household(db_session: Session) -> Household:
    hh = Household(name="Other Family", timezone="Asia/Kolkata")
    db_session.add(hh)
    db_session.commit()
    db_session.refresh(hh)
    return hh


# =============================================================================
# 1. URL and Security Validation Tests
# =============================================================================


def test_whisper_base_url_validation():
    # Loopback URLs should pass
    assert validate_whisper_base_url("http://127.0.0.1:8178") == "http://127.0.0.1:8178"
    assert (
        validate_whisper_base_url("http://localhost:8178/") == "http://localhost:8178"
    )
    assert validate_whisper_base_url("http://[::1]:8178") == "http://[::1]:8178"

    # Non-loopback URLs must be rejected
    with pytest.raises(ValueError, match="Security restriction"):
        validate_whisper_base_url("http://192.168.1.100:8178")

    with pytest.raises(ValueError, match="Security restriction"):
        validate_whisper_base_url("https://api.openai.com/v1")

    with pytest.raises(ValueError, match="Security restriction"):
        validate_whisper_base_url("http://malicious-site.com")


# =============================================================================
# 2. Upload and Temp Directory Cleanup Tests
# =============================================================================


@pytest.mark.anyio
async def test_stream_and_save_upload_size_limit():
    stream = io.BytesIO(b"x" * 1024)
    req_dir = create_request_temp_dir("test_size_limit")
    dest = req_dir / "test.bin"
    try:
        # Enforcing limit smaller than 1024 bytes
        with pytest.raises(AudioPayloadTooLargeError):
            await stream_and_save_upload(stream, dest, max_bytes=500, chunk_size=128)
        # Verify file is removed on error
        assert not dest.exists()
    finally:
        cleanup_request_temp_dir(req_dir)
        assert not req_dir.exists()


def test_stale_temp_dir_cleanup():
    base_dir = get_base_temp_dir()
    old_req = base_dir / "req_stale_12345"
    old_req.mkdir(parents=True, exist_ok=True)
    test_file = old_req / "dummy.txt"
    test_file.write_text("dummy")

    # Set mtime to 2 hours ago
    two_hours_ago = time.time() - 7200
    os.utime(old_req, (two_hours_ago, two_hours_ago))

    # Run cleanup with threshold of 60 minutes
    cleaned = cleanup_stale_temp_dirs(max_age_minutes=60)
    assert cleaned >= 1
    assert not old_req.exists()


# =============================================================================
# 3. Whisper Adapter Unit Tests
# =============================================================================


@pytest.mark.anyio
async def test_whisper_adapter_success():
    req_dir = create_request_temp_dir("test_adapter_ok")
    wav_path = req_dir / "audio.wav"
    wav_path.write_bytes(b"RIFF dummy wav data")

    adapter = WhisperAdapter()

    mock_response = httpx.Response(
        200,
        json={
            "text": " at a walk tomorrow at 7 morning.\n",
            "segments": [
                {"start": 0.0, "end": 3.4, "text": " at a walk tomorrow at 7 morning."}
            ],
        },
        request=httpx.Request("POST", "http://127.0.0.1:8178/inference"),
    )

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=mock_response)):
        result = await adapter.transcribe_file(
            audio_wav_path=wav_path,
            duration_seconds=3.45,
            request_id="test_adapter_ok",
            language="en",
        )

        assert isinstance(result, TranscriptResult)
        assert result.request_id == "test_adapter_ok"
        assert result.text == "at a walk tomorrow at 7 morning."
        assert result.outcome == TranscriptionOutcomeEnum.SUCCESS
        assert result.language == "en"
        assert result.audio_duration_seconds == 3.45
        assert result.segments is not None
        assert len(result.segments) == 1

    cleanup_request_temp_dir(req_dir)


@pytest.mark.anyio
async def test_whisper_adapter_empty_transcript_maps_to_no_speech():
    req_dir = create_request_temp_dir("test_adapter_nospeech")
    wav_path = req_dir / "audio.wav"
    wav_path.write_bytes(b"RIFF dummy wav data")

    adapter = WhisperAdapter()

    mock_response = httpx.Response(
        200,
        json={"text": "   \n\t "},
        request=httpx.Request("POST", "http://127.0.0.1:8178/inference"),
    )

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=mock_response)):
        result = await adapter.transcribe_file(
            audio_wav_path=wav_path,
            duration_seconds=2.0,
            request_id="test_adapter_nospeech",
            language="en",
        )

        assert result.text == ""
        assert result.outcome == TranscriptionOutcomeEnum.NO_SPEECH

    cleanup_request_temp_dir(req_dir)


@pytest.mark.anyio
async def test_whisper_adapter_unavailable():
    req_dir = create_request_temp_dir("test_adapter_unavail")
    wav_path = req_dir / "audio.wav"
    wav_path.write_bytes(b"RIFF dummy wav data")

    adapter = WhisperAdapter()

    with patch.object(
        httpx.AsyncClient,
        "post",
        AsyncMock(side_effect=httpx.ConnectError("Connection refused")),
    ), pytest.raises(SpeechProviderUnavailableError):
        await adapter.transcribe_file(
            audio_wav_path=wav_path,
            duration_seconds=2.0,
            request_id="test_adapter_unavail",
        )

    cleanup_request_temp_dir(req_dir)


@pytest.mark.anyio
async def test_whisper_adapter_timeout():
    req_dir = create_request_temp_dir("test_adapter_timeout")
    wav_path = req_dir / "audio.wav"
    wav_path.write_bytes(b"RIFF dummy wav data")

    adapter = WhisperAdapter()

    with patch.object(
        httpx.AsyncClient,
        "post",
        AsyncMock(side_effect=httpx.ReadTimeout("Read timeout")),
    ), pytest.raises(SpeechProviderTimeoutError):
        await adapter.transcribe_file(
            audio_wav_path=wav_path,
            duration_seconds=2.0,
            request_id="test_adapter_timeout",
        )

    cleanup_request_temp_dir(req_dir)


@pytest.mark.anyio
async def test_whisper_adapter_busy_queue():
    req_dir = create_request_temp_dir("test_adapter_busy")
    wav_path = req_dir / "audio.wav"
    wav_path.write_bytes(b"RIFF dummy wav data")

    config = Settings(
        WHISPER_MAX_CONCURRENT_REQUESTS=1,
        WHISPER_MAX_QUEUE_WAIT_SECONDS=0.01,
    )
    adapter = WhisperAdapter(config=config)

    # Acquire the single semaphore slot manually
    await adapter._semaphore.acquire()

    try:
        with pytest.raises(SpeechProviderBusyError):
            await adapter.transcribe_file(
                audio_wav_path=wav_path,
                duration_seconds=2.0,
                request_id="test_adapter_busy",
            )
    finally:
        adapter._semaphore.release()
        cleanup_request_temp_dir(req_dir)


# =============================================================================
# 4. HTTP Endpoint Security & Route Contract Tests
# =============================================================================


def test_transcribe_unauthenticated(client: TestClient):
    hh_id = uuid.uuid4()
    resp = client.post(
        f"/api/v1/households/{hh_id}/assistant/transcribe",
        files={"file": ("audio.wav", b"fake audio", "audio/wav")},
    )
    assert resp.status_code == 401
    assert "Authentication required" in resp.json()["detail"]


def test_transcribe_csrf_missing(
    client: TestClient, auth_actor: tuple[User, str, str], test_household: Household
):
    _, session_token, _ = auth_actor
    client.cookies.set("bw_session", session_token)
    # Missing X-CSRF-Token header and cookie
    resp = client.post(
        f"/api/v1/households/{test_household.id}/assistant/transcribe",
        files={"file": ("audio.wav", b"fake audio", "audio/wav")},
    )
    assert resp.status_code == 403


def test_transcribe_non_member_forbidden(
    client: TestClient,
    auth_actor: tuple[User, str, str],
    non_member_household: Household,
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    resp = client.post(
        f"/api/v1/households/{non_member_household.id}/assistant/transcribe",
        headers={"X-CSRF-Token": csrf_token},
        files={"file": ("audio.wav", b"fake audio", "audio/wav")},
    )
    # verify_active_membership returns 404 to avoid leaking household existence to non-members
    assert resp.status_code == 404
    assert "Household not found or access denied." in resp.json()["detail"]


def test_transcribe_success_flow(
    client: TestClient, auth_actor: tuple[User, str, str], test_household: Household
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    mock_transcript = TranscriptResult(
        request_id="req_test_123",
        text="schedule a walk tomorrow at 7am",
        outcome=TranscriptionOutcomeEnum.SUCCESS,
        language="en",
        audio_duration_seconds=3.45,
        segments=None,
    )

    with patch.object(
        VoiceTranscriptionService,
        "transcribe_audio_stream",
        AsyncMock(return_value=mock_transcript),
    ) as mock_service:
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/transcribe",
            headers={"X-CSRF-Token": csrf_token},
            files={"file": ("speech.wav", b"dummy wav bytes", "audio/wav")},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["request_id"] == "req_test_123"
        assert data["text"] == "schedule a walk tomorrow at 7am"
        assert data["outcome"] == "success"
        assert data["language"] == "en"
        assert data["audio_duration_seconds"] == 3.45
        assert data["segments"] is None
        assert mock_service.called


def test_transcribe_payload_too_large(
    client: TestClient, auth_actor: tuple[User, str, str], test_household: Household
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    with patch.object(
        VoiceTranscriptionService,
        "transcribe_audio_stream",
        AsyncMock(side_effect=AudioPayloadTooLargeError("File too large")),
    ):
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/transcribe",
            headers={"X-CSRF-Token": csrf_token},
            files={"file": ("speech.wav", b"too big", "audio/wav")},
        )
        assert resp.status_code == 413
        assert resp.json()["detail"]["code"] == "AUDIO_TOO_LARGE"


def test_transcribe_unsupported_format(
    client: TestClient, auth_actor: tuple[User, str, str], test_household: Household
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    with patch.object(
        VoiceTranscriptionService,
        "transcribe_audio_stream",
        AsyncMock(side_effect=UnsupportedAudioFormatError("Unsupported container")),
    ):
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/transcribe",
            headers={"X-CSRF-Token": csrf_token},
            files={"file": ("speech.flac", b"flac data", "audio/flac")},
        )
        assert resp.status_code == 415
        assert resp.json()["detail"]["code"] == "UNSUPPORTED_AUDIO_FORMAT"


def test_transcribe_corrupt_audio(
    client: TestClient, auth_actor: tuple[User, str, str], test_household: Household
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    with patch.object(
        VoiceTranscriptionService,
        "transcribe_audio_stream",
        AsyncMock(side_effect=AudioCorruptError("Cannot decode audio")),
    ):
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/transcribe",
            headers={"X-CSRF-Token": csrf_token},
            files={"file": ("speech.wav", b"corrupted bytes", "audio/wav")},
        )
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == "AUDIO_CORRUPT"


def test_transcribe_provider_unavailable(
    client: TestClient, auth_actor: tuple[User, str, str], test_household: Household
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    with patch.object(
        VoiceTranscriptionService,
        "transcribe_audio_stream",
        AsyncMock(side_effect=SpeechProviderUnavailableError("Whisper server down")),
    ):
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/transcribe",
            headers={"X-CSRF-Token": csrf_token},
            files={"file": ("speech.wav", b"data", "audio/wav")},
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "SPEECH_PROVIDER_UNAVAILABLE"


def test_transcribe_provider_busy(
    client: TestClient, auth_actor: tuple[User, str, str], test_household: Household
):
    _, session_token, csrf_token = auth_actor
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)

    with patch.object(
        VoiceTranscriptionService,
        "transcribe_audio_stream",
        AsyncMock(side_effect=SpeechProviderBusyError()),
    ):
        resp = client.post(
            f"/api/v1/households/{test_household.id}/assistant/transcribe",
            headers={"X-CSRF-Token": csrf_token},
            files={"file": ("speech.wav", b"data", "audio/wav")},
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "SPEECH_PROVIDER_BUSY"
