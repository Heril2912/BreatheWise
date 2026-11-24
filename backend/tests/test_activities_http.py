import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.main import app


def create_user_session(
    email: str,
    name: str = "Test User",
    password: str = "Password123",
) -> tuple[TestClient, str, uuid.UUID]:
    """Create an isolated TestClient with its own cookie jar and registered user."""
    client = TestClient(app, base_url="http://localhost:8000")
    res = client.post(
        "/api/v1/auth/register",
        json={"display_name": name, "email": email, "password": password},
    )
    assert res.status_code == 200
    user_id = uuid.UUID(res.json()["user"]["id"])
    csrf_token = res.cookies.get(settings.CSRF_COOKIE_NAME)
    return client, csrf_token, user_id


def create_household(
    client: TestClient, csrf_token: str, name: str = "Family Test"
) -> uuid.UUID:
    res = client.post(
        "/api/v1/households",
        json={"name": name, "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert res.status_code == 200
    return uuid.UUID(res.json()["household"]["id"])


# -------------------------------------------------------------------------
# Test Cases
# -------------------------------------------------------------------------


def test_full_activity_http_lifecycle(client: TestClient, db_session: Session):
    """
    Successful HTTP workflow:
    - Create activity with proper CSRF/origin context & Idempotency-Key.
    - Retrieve via GET in a fresh session.
    - List/query and locate it.
    - Edit one field with expected version.
    - Retrieve again and verify version increment.
    - Explicitly clear an optional field.
    - Confirm untouched fields remain unchanged.
    """
    user_client, csrf, _user_id = create_user_session("http_user1@example.com", "HTTP User 1")
    hh_id = create_household(user_client, csrf, "HTTP Household 1")

    # 1. Create activity
    create_payload = {
        "title": "Evening Walk",
        "description": "Wear N95 mask if PM2.5 > 150",
        "location": "Community Park",
        "scheduled_date": "2026-11-26",
    }
    create_res = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json=create_payload,
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "key-act-001"},
    )
    assert create_res.status_code == 201
    created_data = create_res.json()
    activity_id = created_data["id"]
    assert created_data["title"] == "Evening Walk"
    assert created_data["version"] == 1
    assert created_data["scheduled_date"] == "2026-11-26"
    assert created_data["scheduled_start"] is None

    # 2. Retrieve via GET
    get_res = user_client.get(f"/api/v1/households/{hh_id}/activities/{activity_id}")
    assert get_res.status_code == 200
    get_data = get_res.json()
    assert get_data["id"] == activity_id
    assert get_data["location"] == "Community Park"

    # 3. List/query
    list_res = user_client.get(
        f"/api/v1/households/{hh_id}/activities",
        params={"from_date": "2026-11-25", "to_date": "2026-11-27", "limit": 10},
    )
    assert list_res.status_code == 200
    list_data = list_res.json()
    assert list_data["total_count"] == 1
    assert list_data["activities"][0]["id"] == activity_id

    # 4. Edit one field (location) with expected_version=1
    patch_payload = {
        "expected_version": 1,
        "location": "Lake Loop",
    }
    patch_res = user_client.patch(
        f"/api/v1/households/{hh_id}/activities/{activity_id}",
        json=patch_payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert patch_res.status_code == 200
    patch_data = patch_res.json()
    assert patch_data["location"] == "Lake Loop"
    assert patch_data["version"] == 2
    assert patch_data["title"] == "Evening Walk"
    assert patch_data["description"] == "Wear N95 mask if PM2.5 > 150"

    # 5. Clear description explicitly
    clear_payload = {
        "expected_version": 2,
        "clear_fields": ["description"],
    }
    clear_res = user_client.patch(
        f"/api/v1/households/{hh_id}/activities/{activity_id}",
        json=clear_payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert clear_res.status_code == 200
    clear_data = clear_res.json()
    assert clear_data["description"] is None
    assert clear_data["location"] == "Lake Loop"
    assert clear_data["title"] == "Evening Walk"
    assert clear_data["version"] == 3


def test_http_auth_and_csrf_origin_guards(client: TestClient, db_session: Session):
    """Mutating endpoints enforce auth, CSRF headers, and origin check."""
    user_client, csrf, _ = create_user_session("http_auth@example.com")
    hh_id = create_household(user_client, csrf)

    # 1. Unauthenticated request -> 401
    anon_client = TestClient(app, base_url="http://localhost:8000")
    anon_res = anon_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={"title": "Unauthorized Activity"},
    )
    assert anon_res.status_code == 401

    # 2. Missing CSRF header on POST -> 403
    no_csrf_res = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={"title": "Missing CSRF"},
    )
    assert no_csrf_res.status_code == 403

    # 3. Invalid Origin header -> 403
    bad_origin_res = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={"title": "Bad Origin"},
        headers={"X-CSRF-Token": csrf, "Origin": "http://evil-attacker.com"},
    )
    assert bad_origin_res.status_code == 403
    assert "Cross-origin request rejected" in bad_origin_res.json()["detail"]


def test_http_cross_household_and_privacy_boundaries(client: TestClient, db_session: Session):
    """Cross-household access and other-adult privacy enforcement returns 404 (no existence leak)."""
    client_a, csrf_a, _user_a_id = create_user_session("user_a@example.com")
    client_b, csrf_b, _user_b_id = create_user_session("user_b@example.com")

    hh_a = create_household(client_a, csrf_a, "Household A")
    hh_b = create_household(client_b, csrf_b, "Household B")

    # A creates activity in HH A
    res_a = client_a.post(
        f"/api/v1/households/{hh_a}/activities",
        json={"title": "Household A Secret Task"},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert res_a.status_code == 201
    act_a_id = res_a.json()["id"]

    # B attempts to read A's activity via HH A -> 404
    b_read_hh_a = client_b.get(f"/api/v1/households/{hh_a}/activities/{act_a_id}")
    assert b_read_hh_a.status_code == 404

    # B attempts to read A's activity via HH B -> 404
    b_read_hh_b = client_b.get(f"/api/v1/households/{hh_b}/activities/{act_a_id}")
    assert b_read_hh_b.status_code == 404

    # B attempts to edit A's activity -> 404
    b_patch = client_b.patch(
        f"/api/v1/households/{hh_a}/activities/{act_a_id}",
        json={"expected_version": 1, "title": "Tampered"},
        headers={"X-CSRF-Token": csrf_b},
    )
    assert b_patch.status_code == 404


def test_http_managed_child_permissions(client: TestClient, db_session: Session):
    """Child activity permissions: guardian permitted, non-guardian denied (403/404)."""
    admin_client, csrf_admin, _admin_id = create_user_session("child_admin@example.com", "Admin")
    hh_id = create_household(admin_client, csrf_admin, "Family With Child")

    # Invite member who will be guardian
    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    token = inv_res.json()["token"]

    guardian_client, csrf_guardian, _guardian_id = create_user_session("child_guardian@example.com", "Guardian")
    guardian_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": token},
        headers={"X-CSRF-Token": csrf_guardian},
    )

    # Guardian creates child profile (atomic guardianship)
    child_res = guardian_client.post(
        f"/api/v1/households/{hh_id}/children",
        json={"display_name": "Kavya", "age_group": "child", "confirm_management": True},
        headers={"X-CSRF-Token": csrf_guardian},
    )
    child_id = child_res.json()["child"]["id"]

    # Non-guardian admin attempts to create activity for Kavya -> 403 Forbidden
    admin_child_act_res = admin_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={
            "title": "Admin Created Child Activity",
            "subject_type": "child",
            "subject_child_id": child_id,
        },
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert admin_child_act_res.status_code == 403
    assert "Only active guardians may create or edit activities for a child" in admin_child_act_res.json()["detail"]

    # Guardian creates activity for Kavya -> 201 Created
    guardian_act_res = guardian_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={
            "title": "Kavya School Walk",
            "subject_type": "child",
            "subject_child_id": child_id,
            "scheduled_date": "2026-11-26",
        },
        headers={"X-CSRF-Token": csrf_guardian},
    )
    assert guardian_act_res.status_code == 201
    child_act_id = guardian_act_res.json()["id"]

    # Non-guardian admin attempts to view child activity -> 404 Not Found
    admin_view_res = admin_client.get(f"/api/v1/households/{hh_id}/activities/{child_act_id}")
    assert admin_view_res.status_code == 404

    # Guardian can view child activity -> 200 OK
    guardian_view_res = guardian_client.get(f"/api/v1/households/{hh_id}/activities/{child_act_id}")
    assert guardian_view_res.status_code == 200
    assert guardian_view_res.json()["title"] == "Kavya School Walk"


def test_http_optimistic_concurrency_conflict(client: TestClient, db_session: Session):
    """Stale expected_version returns 409 Conflict."""
    user_client, csrf, _ = create_user_session("occ_user@example.com")
    hh_id = create_household(user_client, csrf)

    res = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={"title": "OCC Initial Title"},
        headers={"X-CSRF-Token": csrf},
    )
    act_id = res.json()["id"]

    # First update advances version to 2
    update_res1 = user_client.patch(
        f"/api/v1/households/{hh_id}/activities/{act_id}",
        json={"expected_version": 1, "title": "Version 2 Title"},
        headers={"X-CSRF-Token": csrf},
    )
    assert update_res1.status_code == 200
    assert update_res1.json()["version"] == 2

    # Concurrent/stale update using expected_version=1 -> 409 Conflict
    stale_res = user_client.patch(
        f"/api/v1/households/{hh_id}/activities/{act_id}",
        json={"expected_version": 1, "title": "Stale Overwrite Attempt"},
        headers={"X-CSRF-Token": csrf},
    )
    assert stale_res.status_code == 409
    assert "Stale version conflict" in stale_res.json()["detail"]


def test_http_idempotent_creation_replay_and_conflict(client: TestClient, db_session: Session):
    """Idempotent creation replay returns 200 and existing activity; conflicting payload returns 409."""
    user_client, csrf, _ = create_user_session("idem_user@example.com")
    hh_id = create_household(user_client, csrf)

    payload = {
        "title": "Clean AC Filter",
        "location": "Master Bedroom",
    }
    # Initial create -> 201 Created
    res1 = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json=payload,
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "key-ac-filter"},
    )
    assert res1.status_code == 201
    act1_id = res1.json()["id"]

    # Replay with same key & identical payload -> 200 OK with same activity ID
    res2 = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json=payload,
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "key-ac-filter"},
    )
    assert res2.status_code == 200
    assert res2.json()["id"] == act1_id

    # Conflicting payload with same key -> 409 Conflict
    conflict_payload = {
        "title": "Conflicting Title With Same Key",
        "location": "Master Bedroom",
    }
    res_conflict = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json=conflict_payload,
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "key-ac-filter"},
    )
    assert res_conflict.status_code == 409
    assert "Idempotency key has already been used with a different payload" in res_conflict.json()["detail"]


def test_http_strict_contract_rejection(client: TestClient, db_session: Session):
    """Unknown/extra fields and invalid schedule ranges are rejected with 422."""
    user_client, csrf, _ = create_user_session("contract_user@example.com")
    hh_id = create_household(user_client, csrf)

    # 1. Unknown extra field in create
    extra_field_res = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={"title": "Extra Field", "invented_field": "disallowed"},
        headers={"X-CSRF-Token": csrf},
    )
    assert extra_field_res.status_code == 422

    # 2. Unknown extra field in update
    extra_patch_res = user_client.patch(
        f"/api/v1/households/{hh_id}/activities/{uuid.uuid4()}",
        json={"expected_version": 1, "actor_id": str(uuid.uuid4())},
        headers={"X-CSRF-Token": csrf},
    )
    assert extra_patch_res.status_code == 422

    # 3. Conflicting schedule fields
    conflict_sched_res = user_client.post(
        f"/api/v1/households/{hh_id}/activities",
        json={
            "title": "Conflict Schedule",
            "scheduled_date": "2026-11-25",
            "scheduled_start": "2026-11-25T10:00:00Z",
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert conflict_sched_res.status_code == 422
    assert "cannot set both scheduled_date and scheduled_start" in conflict_sched_res.text
