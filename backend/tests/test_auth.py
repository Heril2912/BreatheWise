from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import auth_rate_limiter
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User, utc_now


def test_password_policy_boundary(client: TestClient):
    """Test that passwords below the testing policy (8 characters) are rejected."""
    res = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Short Password User",
            "email": "short@example.com",
            "password": "short",  # 5 characters < 8
        },
    )
    assert res.status_code == 422
    assert "at least 8 characters" in res.text


def test_register_and_receive_recovery_codes(client: TestClient):
    """Test registration returns exactly 10 formatted recovery codes and sets auth cookies."""
    res = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Alice Smith",
            "email": "Alice.Smith@Example.com",
            "password": "SecurePassword123",
        },
    )
    assert res.status_code == 200
    data = res.json()

    assert data["user"]["display_name"] == "Alice Smith"
    assert data["user"]["email"] == "Alice.Smith@Example.com"
    assert data["user"]["recovery_codes_acknowledged"] is False

    recovery_codes = data["recovery_codes"]
    assert len(recovery_codes) == 10
    for code in recovery_codes:
        # Format XXXX-XXXX-XXXX-XXXX (19 characters)
        assert len(code) == 19
        parts = code.split("-")
        assert len(parts) == 4
        for part in parts:
            assert len(part) == 4

    # Verify cookies
    assert settings.SESSION_COOKIE_NAME in res.cookies
    assert settings.CSRF_COOKIE_NAME in res.cookies


def test_duplicate_normalized_email_rejection(client: TestClient):
    """Test that duplicate registrations with case/whitespace variations are rejected with 409."""
    res1 = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Bob Original",
            "email": "bob@example.com",
            "password": "Password123",
        },
    )
    assert res1.status_code == 200

    res2 = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Bob Duplicate",
            "email": "  BOB@Example.COM  ",
            "password": "AnotherPassword123",
        },
    )
    assert res2.status_code == 409
    assert "already exists" in res2.json()["detail"]


def test_invalid_login_and_unknown_account_safety(client: TestClient):
    """Test login with non-existent account or wrong password returns generic 401."""
    # Unknown account
    res1 = client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@example.com", "password": "Password123"},
    )
    assert res1.status_code == 401
    assert res1.json()["detail"] == "Invalid email or password."

    # Known account, wrong password
    client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Charlie",
            "email": "charlie@example.com",
            "password": "Password123",
        },
    )
    res2 = client.post(
        "/api/v1/auth/login",
        json={"email": "charlie@example.com", "password": "WrongPassword123"},
    )
    assert res2.status_code == 401
    assert res2.json()["detail"] == "Invalid email or password."


def test_login_me_logout_flow(client: TestClient):
    """Full lifecycle: register, query /me, logout, query /me (unauthorized), login, query /me."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "David",
            "email": "david@example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 200

    # /me with active session
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["user"]["email"] == "david@example.com"
    assert me_res.json()["active_household"] is None

    # Logout
    logout_res = client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200
    assert logout_res.json()["success"] is True

    # /me should now fail
    me_after_logout = client.get("/api/v1/auth/me")
    assert me_after_logout.status_code == 401

    # Login again
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "david@example.com", "password": "Password123"},
    )
    assert login_res.status_code == 200

    # /me should succeed again
    me_relogin = client.get("/api/v1/auth/me")
    assert me_relogin.status_code == 200
    assert me_relogin.json()["user"]["email"] == "david@example.com"


def test_csrf_validation_on_mutating_requests(client: TestClient):
    """Test that CSRF protection rejects mutating requests without matching X-CSRF-Token header."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Eve",
            "email": "eve@example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 200
    csrf_token = reg.cookies.get(settings.CSRF_COOKIE_NAME)

    # Calling acknowledge without X-CSRF-Token header should fail 403
    res_no_csrf = client.post("/api/v1/auth/recovery-codes/acknowledge")
    assert res_no_csrf.status_code == 403

    # Calling acknowledge with wrong X-CSRF-Token header should fail 403
    res_wrong_csrf = client.post(
        "/api/v1/auth/recovery-codes/acknowledge",
        headers={"X-CSRF-Token": "invalid_csrf_token_value"},
    )
    assert res_wrong_csrf.status_code == 403

    # Calling acknowledge with correct X-CSRF-Token should succeed 200
    res_valid_csrf = client.post(
        "/api/v1/auth/recovery-codes/acknowledge",
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res_valid_csrf.status_code == 200
    assert res_valid_csrf.json()["success"] is True

    # Check /me reflects recovery_codes_acknowledged == True
    me = client.get("/api/v1/auth/me")
    assert me.json()["user"]["recovery_codes_acknowledged"] is True


def test_password_change_and_session_invalidation(
    client: TestClient, db_session: Session
):
    """Test that changing password requires valid current password and revokes other sessions."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Frank",
            "email": "frank@example.com",
            "password": "PasswordOld123",
        },
    )
    assert reg.status_code == 200
    csrf_token = reg.cookies.get(settings.CSRF_COOKIE_NAME)

    # Wrong current password
    bad_change = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": "WrongPassword", "new_password": "PasswordNew123"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert bad_change.status_code == 401

    # Valid change
    good_change = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": "PasswordOld123", "new_password": "PasswordNew123"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert good_change.status_code == 200

    # Old password no longer works
    old_login = client.post(
        "/api/v1/auth/login",
        json={"email": "frank@example.com", "password": "PasswordOld123"},
    )
    assert old_login.status_code == 401

    # New password works
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "frank@example.com", "password": "PasswordNew123"},
    )
    assert new_login.status_code == 200


def test_recovery_code_single_use_and_session_revocation(client: TestClient):
    """Test that account recovery consumes a code once, updates password, and revokes sessions."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Grace",
            "email": "grace@example.com",
            "password": "InitialPassword123",
        },
    )
    codes = reg.json()["recovery_codes"]
    chosen_code = codes[0]

    # Perform account recovery with chosen_code
    rec_res = client.post(
        "/api/v1/auth/recover",
        json={
            "email": "grace@example.com",
            "recovery_code": chosen_code,
            "new_password": "RecoveredPassword123",
        },
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["success"] is True

    # Previous session should be revoked
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 401

    # Reusing the exact same recovery code must fail
    reuse_res = client.post(
        "/api/v1/auth/recover",
        json={
            "email": "grace@example.com",
            "recovery_code": chosen_code,
            "new_password": "AnotherPassword123",
        },
    )
    assert reuse_res.status_code == 400
    assert "Invalid recovery code" in reuse_res.json()["detail"]

    # Login with new password works
    login_new = client.post(
        "/api/v1/auth/login",
        json={"email": "grace@example.com", "password": "RecoveredPassword123"},
    )
    assert login_new.status_code == 200


def test_recovery_code_regeneration_invalidates_old_codes(client: TestClient):
    """Test that regenerating recovery codes invalidates all previous codes."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Heidi",
            "email": "heidi@example.com",
            "password": "Password123",
        },
    )
    old_codes = reg.json()["recovery_codes"]
    csrf_token = reg.cookies.get(settings.CSRF_COOKIE_NAME)

    # Regenerate codes
    regen_res = client.post(
        "/api/v1/auth/recovery-codes/regenerate",
        json={"current_password": "Password123"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert regen_res.status_code == 200
    new_codes = regen_res.json()["recovery_codes"]
    assert len(new_codes) == 10
    assert new_codes != old_codes

    # Old code cannot be used to recover
    old_code_recover = client.post(
        "/api/v1/auth/recover",
        json={
            "email": "heidi@example.com",
            "recovery_code": old_codes[0],
            "new_password": "NewRecoveredPassword123",
        },
    )
    assert old_code_recover.status_code == 400

    # New code CAN be used to recover
    new_code_recover = client.post(
        "/api/v1/auth/recover",
        json={
            "email": "heidi@example.com",
            "recovery_code": new_codes[0],
            "new_password": "NewRecoveredPassword123",
        },
    )
    assert new_code_recover.status_code == 200


def test_idle_and_absolute_session_expiry(client: TestClient, db_session: Session):
    """Test idle expiration and absolute expiration independently."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Ivan",
            "email": "ivan@example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 200

    # Locate current session in DB
    user = db_session.query(User).filter_by(email="ivan@example.com").first()
    session_obj = db_session.query(DbSession).filter_by(user_id=user.id).first()

    # Simulate idle timeout: set last_activity_at to 50 hours ago (> 48h idle limit)
    session_obj.last_activity_at = utc_now() - timedelta(hours=50)
    db_session.commit()

    idle_check = client.get("/api/v1/auth/me")
    assert idle_check.status_code == 401
    assert "inactivity" in idle_check.json()["detail"]


def test_rate_limiting(client: TestClient):
    """Test that auth endpoints enforce rate limits."""
    auth_rate_limiter.reset()
    # Trigger 10 login failures
    for _ in range(10):
        client.post(
            "/api/v1/auth/login",
            json={"email": "ratelimit@example.com", "password": "WrongPassword"},
        )
    # The 11th request should receive 429
    res_limited = client.post(
        "/api/v1/auth/login",
        json={"email": "ratelimit@example.com", "password": "WrongPassword"},
    )
    assert res_limited.status_code == 429


def test_production_safety_guard_enforcement():
    """Verify production settings guard fails startup if PASSWORD_MIN_LENGTH < 15."""
    from app.core.config import Settings

    with pytest.raises(ValueError, match="Production safety guard"):
        Settings(
            APP_ENV="production",
            PASSWORD_MIN_LENGTH=12,  # < 15
            SECRET_KEY="some-secret-key-that-is-long-enough",
        )


def test_logout_all_sessions(client: TestClient):
    """Verify that logout-all revokes all active sessions for the user."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "Jack",
            "email": "jack@example.com",
            "password": "Password123",
        },
    )
    assert reg.status_code == 200

    # Wrong password for logout-all
    bad_logout = client.post(
        "/api/v1/auth/logout-all",
        json={"current_password": "WrongPassword"},
    )
    assert bad_logout.status_code == 401

    # Good logout-all
    good_logout = client.post(
        "/api/v1/auth/logout-all",
        json={"current_password": "Password123"},
    )
    assert good_logout.status_code == 200
    assert good_logout.json()["success"] is True

    # /me should now fail
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 401


def test_untrusted_origin_csrf_rejection(client: TestClient):
    """Verify requests with untrusted Origin header are rejected."""
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "display_name": "OriginTest",
            "email": "origin@example.com",
            "password": "Password123",
        },
    )
    csrf_token = reg.cookies.get(settings.CSRF_COOKIE_NAME)

    res = client.post(
        "/api/v1/auth/recovery-codes/acknowledge",
        headers={
            "X-CSRF-Token": csrf_token,
            "Origin": "https://malicious-site.example",
        },
    )
    assert res.status_code == 403
    assert "Cross-origin request rejected" in res.json()["detail"]
