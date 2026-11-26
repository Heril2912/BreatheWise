"""
Focused tests for Phase 8A.3: Moonshine Medium Streaming STT integration.

Covers:
- MoonshineAdapter: success, no_speech, unavailable, busy, timeout, loopback validation.
- POST /api/v1/households/{household_id}/assistant/transcribe auth & error mapping.
- Generic STT temp-dir helpers.
"""

from __future__ import annotations

import asyncio
import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.audio import (
    cleanup_request_temp_dir,
    create_request_temp_dir,
    get_base_temp_dir,
)
from app.ai.exceptions import (
    SpeechProviderBusyError,
    SpeechProviderTimeoutError,
    SpeechProviderUnavailableError,
)
from app.ai.moonshine_adapter import MoonshineAdapter, validate_moonshine_base_url
from app.ai.schemas import TranscriptionOutcomeEnum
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


def test_validate_moonshine_base_url_rejects_non_loopback():
    assert validate_moonshine_base_url("http://127.0.0.1:8178/") == "http://127.0.0.1:8178"
    with pytest.raises(SpeechProviderUnavailableError):
        validate_moonshine_base_url("http://192.168.1.50:8178")


def test_moonshine_adapter_success_and_no_speech(tmp_path: Path):
    wav_path = tmp_path / "test.wav"
    wav_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    mock_client = AsyncMock(spec=httpx.AsyncClient)
    mock_client.post.return_value = httpx.Response(
        200,
        json={
            "request_id": "req-1",
            "text": "Schedule a walk tomorrow.",
            "outcome": "success",
            "language": "en",
            "audio_duration_seconds": 1.8,
            "segments": [
                {"start_seconds": 0.1, "end_seconds": 1.7, "text": "Schedule a walk tomorrow."}
            ],
        },
    )

    adapter = MoonshineAdapter(config=Settings(), http_client=mock_client)
    res = asyncio.run(adapter.transcribe_file(wav_path, 1.8, "req-1"))
    assert res.outcome == TranscriptionOutcomeEnum.SUCCESS
    assert res.text == "Schedule a walk tomorrow."
    assert res.segments is not None and res.segments[0].start_second == 0.1

    mock_client.post.return_value = httpx.Response(
        200,
        json={
            "request_id": "req-2",
            "text": "",
            "outcome": "no_speech",
            "language": "en",
            "audio_duration_seconds": 0.5,
            "segments": None,
        },
    )
    res_empty = asyncio.run(adapter.transcribe_file(wav_path, 0.5, "req-2"))
    assert res_empty.outcome == TranscriptionOutcomeEnum.NO_SPEECH
    assert res_empty.text == ""


def test_moonshine_adapter_error_mapping(tmp_path: Path):
    wav_path = tmp_path / "test.wav"
    wav_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    mock_client = AsyncMock(spec=httpx.AsyncClient)
    adapter = MoonshineAdapter(config=Settings(), http_client=mock_client)

    mock_client.post.return_value = httpx.Response(
        503, json={"detail": {"code": "SPEECH_PROVIDER_BUSY", "message": "Busy"}}
    )
    with pytest.raises(SpeechProviderBusyError):
        asyncio.run(adapter.transcribe_file(wav_path, 1.0, "req-busy"))

    mock_client.post.side_effect = httpx.ConnectError("Connection refused")
    with pytest.raises(SpeechProviderUnavailableError):
        asyncio.run(adapter.transcribe_file(wav_path, 1.0, "req-unavail"))

    mock_client.post.side_effect = httpx.ReadTimeout("Timed out")
    with pytest.raises(SpeechProviderTimeoutError):
        asyncio.run(adapter.transcribe_file(wav_path, 1.0, "req-timeout"))


def test_transcribe_endpoint_requires_auth(client: TestClient, test_household: Household):
    resp = client.post(
        f"/api/v1/households/{test_household.id}/assistant/transcribe",
        files={"file": ("test.webm", io.BytesIO(b"dummy-audio"), "audio/webm")},
    )
    assert resp.status_code in (401, 403)


def test_stt_temp_dir_cleanup():
    req_dir = create_request_temp_dir("test_phase8a3")
    try:
        assert req_dir.exists()
        assert req_dir.parent == get_base_temp_dir()
    finally:
        cleanup_request_temp_dir(req_dir)
    assert not req_dir.exists()
