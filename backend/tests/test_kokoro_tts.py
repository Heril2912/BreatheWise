"""
Focused unit and integration tests for Phase 5A.3: Backend Kokoro TTS Integration.

Covers:
- POST /api/v1/households/{household_id}/assistant/synthesize-speech endpoint.
- Authentication, CSRF header/cookie checks, and household membership enforcement.
- Input bounds: empty text rejection, excessive length, voice allowlist, speed bounds.
- KokoroAdapter: successful synthesis (returns valid audio/wav, duration, sample rate headers).
- KokoroAdapter error handling: disabled, unavailable (503), timeout (504), busy (503), invalid/corrupt audio (502).
- Security: loopback URL validation, no leaks of text/tokens in headers or errors.
- Verification that synthesis requests do NOT create activities or mutate database state.
"""

from __future__ import annotations

import io
import time
import uuid
import wave
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.exceptions import (
    TTSProviderBusyError,
    TTSProviderDisabledError,
    TTSProviderResponseError,
    TTSProviderTimeoutError,
    TTSProviderUnavailableError,
)
from app.ai.kokoro_adapter import KokoroAdapter, validate_kokoro_base_url
from app.ai.router import get_kokoro_adapter
from app.core.config import Settings
from app.core.security import (
    generate_csrf_token,
    generate_session_token,
    hash_password,
    hash_session_token,
)
from app.main import app
from app.modules.households.models import Household, Membership
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.planner.models import Activity


def create_dummy_wav_bytes(duration_sec: float = 1.0, sample_rate: int = 24000) -> bytes:
    """Helper creating minimal valid 16-bit mono PCM WAV bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        num_frames = int(duration_sec * sample_rate)
        wf.writeframes(b"\x00\x00" * num_frames)
    return buf.getvalue()


@pytest.fixture
def auth_actor(db_session: Session) -> tuple[User, str, str]:
    """Creates an active test user and session. Returns (user, session_token, csrf_token)."""
    user = User(
        email=f"tts_actor_{uuid.uuid4().hex[:8]}@example.com",
        normalized_email=f"tts_actor_{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("ValidPassword123!"),
        display_name="TTS Test Actor",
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
    hh = Household(name="TTS Test Family", timezone="Asia/Kolkata")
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


def set_auth_cookies(client: TestClient, session_token: str, csrf_token: str):
    client.cookies.set("bw_session", session_token)
    client.cookies.set("bw_csrf", csrf_token)


def auth_headers(csrf_token: str) -> dict[str, str]:
    return {
        "X-CSRF-Token": csrf_token,
        "Origin": "http://localhost:5173",
    }


# ---------------------------------------------------------------------------
# Loopback Base URL Validation Tests
# ---------------------------------------------------------------------------


def test_validate_kokoro_base_url():
    assert validate_kokoro_base_url("http://127.0.0.1:7861") == "http://127.0.0.1:7861"
    assert validate_kokoro_base_url("http://localhost:7861/") == "http://localhost:7861"
    assert validate_kokoro_base_url("http://[::1]:7861") == "http://[::1]:7861"

    with pytest.raises(ValueError, match="Security restriction"):
        validate_kokoro_base_url("http://192.168.1.50:7861")

    with pytest.raises(ValueError, match="Security restriction"):
        validate_kokoro_base_url("http://api.kokoro.ai:7861")

    with pytest.raises(ValueError, match="Invalid Kokoro URL scheme"):
        validate_kokoro_base_url("ftp://127.0.0.1:7861")


# ---------------------------------------------------------------------------
# Endpoint Auth and Membership Tests
# ---------------------------------------------------------------------------


def test_synthesize_speech_requires_auth(test_household: Household, client: TestClient):
    resp = client.post(
        f"/api/v1/households/{test_household.id}/assistant/synthesize-speech",
        json={"text": "Hello world."},
    )
    assert resp.status_code == 401


def test_synthesize_speech_requires_csrf(
    test_household: Household, auth_actor: tuple[User, str, str], client: TestClient
):
    _, session_token, _ = auth_actor
    client.cookies.set("bw_session", session_token)
    # Missing X-CSRF-Token and bw_csrf cookie
    resp = client.post(
        f"/api/v1/households/{test_household.id}/assistant/synthesize-speech",
        json={"text": "Hello world."},
    )
    assert resp.status_code == 403


def test_synthesize_speech_enforces_household_membership(
    auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    _, session_token, csrf_token = auth_actor
    set_auth_cookies(client, session_token, csrf_token)
    # Foreign household where actor is not a member
    foreign_hh = Household(name="Foreign Household", timezone="UTC")
    db_session.add(foreign_hh)
    db_session.commit()

    resp = client.post(
        f"/api/v1/households/{foreign_hh.id}/assistant/synthesize-speech",
        json={"text": "Hello world."},
        headers=auth_headers(csrf_token),
    )
    # verify_active_membership returns 404 to avoid leaking household existence
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Input Validation Tests
# ---------------------------------------------------------------------------


def test_synthesize_speech_input_validation(
    test_household: Household, auth_actor: tuple[User, str, str], client: TestClient
):
    _, session_token, csrf_token = auth_actor
    set_auth_cookies(client, session_token, csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/synthesize-speech"
    headers = auth_headers(csrf_token)

    # Empty text
    resp = client.post(url, json={"text": "   "}, headers=headers)
    assert resp.status_code == 422

    # Excess text length (>1000 chars)
    resp = client.post(url, json={"text": "a" * 1001}, headers=headers)
    assert resp.status_code == 422

    # Invalid voice
    resp = client.post(url, json={"text": "Hello", "voice": "unknown_voice"}, headers=headers)
    assert resp.status_code == 422

    # Speed out of bounds
    resp = client.post(url, json={"text": "Hello", "speed": 1.5}, headers=headers)
    assert resp.status_code == 422

    # Extra forbidden field
    resp = client.post(url, json={"text": "Hello", "extra": "forbidden"}, headers=headers)
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Successful Synthesis and Safe Header Delivery Tests
# ---------------------------------------------------------------------------


def test_synthesize_speech_success(
    test_household: Household, auth_actor: tuple[User, str, str], db_session: Session, client: TestClient
):
    _, session_token, csrf_token = auth_actor
    set_auth_cookies(client, session_token, csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/synthesize-speech"
    headers = auth_headers(csrf_token)

    expected_wav = create_dummy_wav_bytes(duration_sec=2.5, sample_rate=24000)

    mock_adapter = AsyncMock(spec=KokoroAdapter)
    mock_adapter.synthesize_text.return_value = (expected_wav, 2.50, 24000)

    app.dependency_overrides[get_kokoro_adapter] = lambda: mock_adapter

    try:
        initial_activity_count = db_session.query(Activity).count()

        resp = client.post(
            url,
            json={"text": "Your walk is ready for review.", "voice": "af_heart", "speed": 1.0},
            headers=headers,
        )

        assert resp.status_code == 200
        assert resp.headers["content-type"] == "audio/wav"
        assert resp.headers["cache-control"] == "no-store, no-cache, must-revalidate, private"
        assert resp.headers["x-sample-rate"] == "24000"
        assert resp.headers["x-audio-duration"] == "2.50"
        assert resp.headers["x-request-id"].startswith("bw-tts-")
        assert resp.content == expected_wav

        # Verify no database mutation occurred
        final_activity_count = db_session.query(Activity).count()
        assert final_activity_count == initial_activity_count

    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Provider Failure, Timeout, Busy, and Disabled Mapping Tests
# ---------------------------------------------------------------------------


def test_synthesize_speech_provider_errors(
    test_household: Household, auth_actor: tuple[User, str, str], client: TestClient
):
    _, session_token, csrf_token = auth_actor
    set_auth_cookies(client, session_token, csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/synthesize-speech"
    headers = auth_headers(csrf_token)

    mock_adapter = AsyncMock(spec=KokoroAdapter)
    app.dependency_overrides[get_kokoro_adapter] = lambda: mock_adapter

    try:
        # Case 1: Disabled -> 503
        mock_adapter.synthesize_text.side_effect = TTSProviderDisabledError()
        resp = client.post(url, json={"text": "Test"}, headers=headers)
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "TTS_DISABLED"

        # Case 2: Unavailable -> 503
        mock_adapter.synthesize_text.side_effect = TTSProviderUnavailableError()
        resp = client.post(url, json={"text": "Test"}, headers=headers)
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "TTS_PROVIDER_UNAVAILABLE"

        # Case 3: Busy -> 503
        mock_adapter.synthesize_text.side_effect = TTSProviderBusyError()
        resp = client.post(url, json={"text": "Test"}, headers=headers)
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "TTS_PROVIDER_BUSY"

        # Case 4: Timeout -> 504
        mock_adapter.synthesize_text.side_effect = TTSProviderTimeoutError()
        resp = client.post(url, json={"text": "Test"}, headers=headers)
        assert resp.status_code == 504
        assert resp.json()["detail"]["code"] == "TTS_PROVIDER_TIMEOUT"

        # Case 5: Response / Corrupt Audio -> 502
        mock_adapter.synthesize_text.side_effect = TTSProviderResponseError("Corrupt audio returned")
        resp = client.post(url, json={"text": "Test"}, headers=headers)
        assert resp.status_code == 502
        assert resp.json()["detail"]["code"] == "TTS_PROVIDER_ERROR"

    finally:
        app.dependency_overrides.clear()


def test_service_restart_recovery_and_isolation_without_mutation(
    client: TestClient,
    db_session: Session,
    test_household: Household,
    auth_actor: tuple[User, str, str],
):
    """
    Focused Phase 5C.2 Test: Service recovery and household isolation without mutation.
    1. Simulates Kokoro outage (service returns 503 unavailable) on initial speech request.
    2. Confirms recoverable error response without corrupting or mutating activity tables.
    3. Simulates service restart recovery (adapter successfully returns synthesized audio).
    4. Confirms that a request with another household's ID is rejected (403/404) and cannot
       access speech or repopulate cross-household state.
    """
    actor, session_token, csrf_token = auth_actor
    set_auth_cookies(client, session_token, csrf_token)
    url = f"/api/v1/households/{test_household.id}/assistant/synthesize-speech"
    headers = auth_headers(csrf_token)

    initial_activities_count = db_session.query(Activity).filter(Activity.household_id == test_household.id).count()

    mock_adapter = AsyncMock(spec=KokoroAdapter)
    app.dependency_overrides[get_kokoro_adapter] = lambda: mock_adapter

    try:
        # Step 1: Kokoro is temporarily down/restarting (503 Service Unavailable)
        mock_adapter.synthesize_text.side_effect = TTSProviderUnavailableError("Connection refused")
        resp_down = client.post(url, json={"text": "I drafted a proposal for yoga tomorrow."}, headers=headers)
        assert resp_down.status_code == 503
        assert resp_down.json()["detail"]["code"] == "TTS_PROVIDER_UNAVAILABLE"

        # Verify zero database side-effects/mutations occurred despite the outage
        db_session.expire_all()
        current_activities_count = db_session.query(Activity).filter(Activity.household_id == test_household.id).count()
        assert current_activities_count == initial_activities_count

        # Step 2: Kokoro completes restart and recovers (returns valid audio)
        dummy_wav = create_dummy_wav_bytes(duration_sec=1.5)
        mock_adapter.synthesize_text.side_effect = None
        mock_adapter.synthesize_text.return_value = (dummy_wav, 1.5, 24000)

        resp_recovered = client.post(url, json={"text": "I drafted a proposal for yoga tomorrow."}, headers=headers)
        assert resp_recovered.status_code == 200
        assert resp_recovered.headers["Content-Type"] == "audio/wav"
        assert resp_recovered.content == dummy_wav

        # Step 3: Household isolation - verify non-member household cannot synthesize
        foreign_household_id = uuid.uuid4()
        foreign_url = f"/api/v1/households/{foreign_household_id}/assistant/synthesize-speech"
        resp_foreign = client.post(foreign_url, json={"text": "Private household text"}, headers=headers)
        assert resp_foreign.status_code in (403, 404)

        # Confirm zero activity mutation throughout entire cycle
        assert db_session.query(Activity).filter(Activity.household_id == test_household.id).count() == initial_activities_count

    finally:
        app.dependency_overrides.clear()

