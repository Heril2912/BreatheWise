from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.households.models import Membership


def create_authenticated_user(
    client: TestClient, email: str, name: str = "Test User"
) -> str:
    res = client.post(
        "/api/v1/auth/register",
        json={"display_name": name, "email": email, "password": "Password123"},
    )
    assert res.status_code == 200
    csrf_token = res.cookies.get(settings.CSRF_COOKIE_NAME)
    return csrf_token


def test_unauthenticated_household_access_denied(client: TestClient):
    """Unauthenticated requests to create or read households must return 401."""
    # Create attempt
    res = client.post(
        "/api/v1/households",
        json={"name": "Greenwood", "timezone": "Asia/Kolkata"},
    )
    assert res.status_code == 401

    # List attempt
    res_list = client.get("/api/v1/me/households")
    assert res_list.status_code == 401


def test_create_household_atomic_and_admin_role(client: TestClient):
    """Creating a household atomically makes the creator an administrator."""
    csrf_token = create_authenticated_user(client, "alice@example.com", "Alice")

    create_res = client.post(
        "/api/v1/households",
        json={"name": "Alice Residence", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert create_res.status_code == 200
    data = create_res.json()
    assert data["household"]["name"] == "Alice Residence"
    assert data["household"]["timezone"] == "Asia/Kolkata"
    assert data["household"]["role"] == "administrator"
    assert data["current_membership"]["role"] == "administrator"
    assert data["current_membership"]["status"] == "active"

    household_id = data["household"]["id"]

    # Verify listing via /me/households
    list_res = client.get("/api/v1/me/households")
    assert list_res.status_code == 200
    h_list = list_res.json()["households"]
    assert len(h_list) == 1
    assert h_list[0]["id"] == household_id
    assert h_list[0]["role"] == "administrator"

    # Verify directory via /households/{id}/members
    members_res = client.get(f"/api/v1/households/{household_id}/members")
    assert members_res.status_code == 200
    members = members_res.json()["members"]
    assert len(members) == 1
    assert members[0]["display_name"] == "Alice"
    assert members[0]["role"] == "administrator"
    assert members[0]["is_current_user"] is True


def test_invalid_name_and_timezone_rejected(client: TestClient):
    """Validation rejects empty/long names and non-IANA timezones."""
    csrf_token = create_authenticated_user(client, "bob@example.com", "Bob")

    # Empty name
    res = client.post(
        "/api/v1/households",
        json={"name": "   ", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res.status_code == 422

    # Name > 120 chars
    res = client.post(
        "/api/v1/households",
        json={"name": "A" * 121, "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res.status_code == 422

    # Invalid / non-IANA timezone
    res = client.post(
        "/api/v1/households",
        json={"name": "Valid Name", "timezone": "UTC+5:30"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res.status_code == 422


def test_duplicate_names_allowed(client: TestClient):
    """Duplicate household names are allowed across households."""
    csrf_token = create_authenticated_user(client, "charlie@example.com", "Charlie")

    res1 = client.post(
        "/api/v1/households",
        json={"name": "Greenwood", "timezone": "America/New_York"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res1.status_code == 200

    res2 = client.post(
        "/api/v1/households",
        json={"name": "Greenwood", "timezone": "America/New_York"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res2.status_code == 200
    assert res1.json()["household"]["id"] != res2.json()["household"]["id"]


def test_idempotent_creation_and_payload_conflict(client: TestClient):
    """Same idempotency key with same payload returns existing household; differing payload yields 409."""
    csrf_token = create_authenticated_user(client, "david@example.com", "David")
    idem_key = "test-idem-key-123"

    # First attempt
    res1 = client.post(
        "/api/v1/households",
        json={"name": "David Home", "timezone": "Europe/London"},
        headers={"X-CSRF-Token": csrf_token, "Idempotency-Key": idem_key},
    )
    assert res1.status_code == 200
    hh_id_1 = res1.json()["household"]["id"]

    # Retried with identical payload & key
    res2 = client.post(
        "/api/v1/households",
        json={"name": "David Home", "timezone": "Europe/London"},
        headers={"X-CSRF-Token": csrf_token, "Idempotency-Key": idem_key},
    )
    assert res2.status_code == 200
    assert res2.json()["household"]["id"] == hh_id_1

    # Reused key with different payload -> 409 Conflict
    res3 = client.post(
        "/api/v1/households",
        json={"name": "Different Home", "timezone": "Europe/London"},
        headers={"X-CSRF-Token": csrf_token, "Idempotency-Key": idem_key},
    )
    assert res3.status_code == 409


def test_cross_household_privacy_and_isolation(client: TestClient):
    """Adult A creates household A; unrelated adult B cannot read summary or member directory."""
    csrf_a = create_authenticated_user(client, "adult_a@example.com", "Adult A")
    res_a = client.post(
        "/api/v1/households",
        json={"name": "Household A", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_a},
    )
    hh_a_id = res_a.json()["household"]["id"]

    # Adult B registers & logs in
    _ = create_authenticated_user(client, "adult_b@example.com", "Adult B")

    # Adult B tries to read Household A
    get_res = client.get(f"/api/v1/households/{hh_a_id}")
    assert get_res.status_code == 404

    # Adult B tries to read Household A member directory
    members_res = client.get(f"/api/v1/households/{hh_a_id}/members")
    assert members_res.status_code == 404


def test_inactive_membership_denied_access(client: TestClient, db_session: Session):
    """Inactive membership loses access to household summary and directory."""
    csrf = create_authenticated_user(client, "eve@example.com", "Eve")
    res = client.post(
        "/api/v1/households",
        json={"name": "Eve Home", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf},
    )
    hh_id = res.json()["household"]["id"]

    # Change membership status to inactive in database
    membership = db_session.query(Membership).filter_by(status="active").first()
    assert membership is not None
    membership.status = "inactive"
    db_session.commit()

    # Now reading should fail with 404 (not found / denied)
    assert client.get(f"/api/v1/households/{hh_id}").status_code == 404
    assert client.get(f"/api/v1/households/{hh_id}/members").status_code == 404
    assert len(client.get("/api/v1/me/households").json()["households"]) == 0


def test_member_directory_privacy(client: TestClient):
    """Member directory only returns user_id, display_name, role, is_current_user - no emails/passwords."""
    csrf = create_authenticated_user(client, "frank@example.com", "Frank")
    res = client.post(
        "/api/v1/households",
        json={"name": "Frank House", "timezone": "America/Chicago"},
        headers={"X-CSRF-Token": csrf},
    )
    hh_id = res.json()["household"]["id"]

    dir_res = client.get(f"/api/v1/households/{hh_id}/members")
    assert dir_res.status_code == 200
    entry = dir_res.json()["members"][0]

    assert "email" not in entry
    assert "password_hash" not in entry
    assert "session_token" not in entry
    assert entry["display_name"] == "Frank"
    assert entry["role"] == "administrator"
    assert entry["is_current_user"] is True
