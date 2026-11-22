from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.main import app


def create_user_session(
    email: str,
    name: str = "Test User",
    password: str = "Password123",
) -> tuple[TestClient, str]:
    """Create an isolated TestClient with its own cookie jar and registered user."""
    client = TestClient(app, base_url="http://localhost:8000")
    res = client.post(
        "/api/v1/auth/register",
        json={"display_name": name, "email": email, "password": password},
    )
    assert res.status_code == 200
    csrf_token = res.cookies.get(settings.CSRF_COOKIE_NAME)
    return client, csrf_token


def test_child_creation_atomic_guardianship_and_isolation(
    client: TestClient, db_session: Session
):
    """Active adult creates profile and becomes guardian atomically; non-guardians get 404."""
    admin_client, csrf_admin = create_user_session(
        "admin_child1@example.com", "Admin One", "Password123"
    )
    hh_res = admin_client.post(
        "/api/v1/households",
        json={"name": "Family Alpha", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = hh_res.json()["household"]["id"]

    # Member joins household
    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    member_client, csrf_member = create_user_session(
        "member_child1@example.com", "Member One", "Password123"
    )
    member_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv_res.json()["token"]},
        headers={"X-CSRF-Token": csrf_member},
    )

    # Member creates child profile with explicit confirmation
    child_res = member_client.post(
        f"/api/v1/households/{hh_id}/children",
        json={
            "display_name": "Aarav",
            "age_group": "child",
            "confirm_management": True,
        },
        headers={"X-CSRF-Token": csrf_member},
    )
    assert child_res.status_code == 200
    child_data = child_res.json()
    child_id = child_data["child"]["id"]
    assert child_data["child"]["display_name"] == "Aarav"
    assert len(child_data["guardians"]) == 1
    assert child_data["guardians"][0]["display_name"] == "Member One"

    # Member sees Aarav in list
    list_res = member_client.get(f"/api/v1/households/{hh_id}/children")
    assert list_res.status_code == 200
    assert len(list_res.json()["children"]) == 1

    # Non-guardian administrator CANNOT see or access Aarav
    admin_list = admin_client.get(f"/api/v1/households/{hh_id}/children")
    assert admin_list.status_code == 200
    assert len(admin_list.json()["children"]) == 0

    admin_child_detail = admin_client.get(
        f"/api/v1/households/{hh_id}/children/{child_id}"
    )
    assert admin_child_detail.status_code == 404
    assert "access denied" in admin_child_detail.json()["detail"].lower()


def test_guardian_invitation_lifecycle_and_reauthentication(client: TestClient):
    """Proposing guardian requires re-auth; pending review is minimal; accept establishes guardianship."""
    admin_client, csrf_admin = create_user_session(
        "admin_child2@example.com", "Admin Two", "Password123"
    )
    hh_res = admin_client.post(
        "/api/v1/households",
        json={"name": "Family Beta", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = hh_res.json()["household"]["id"]

    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    member_client, csrf_member = create_user_session(
        "member_child2@example.com", "Member Two", "MemberPass2"
    )
    member_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv_res.json()["token"]},
        headers={"X-CSRF-Token": csrf_member},
    )
    member_id = admin_client.get(f"/api/v1/households/{hh_id}/members").json()[
        "members"
    ][1]["user_id"]

    # Admin creates child
    child_res = admin_client.post(
        f"/api/v1/households/{hh_id}/children",
        json={
            "display_name": "Diya",
            "age_group": "toddler",
            "confirm_management": True,
        },
        headers={"X-CSRF-Token": csrf_admin},
    )
    child_id = child_res.json()["child"]["id"]

    # Proposing with bad password fails (401)
    bad_prop = admin_client.post(
        f"/api/v1/households/{hh_id}/children/{child_id}/guardians/propose",
        json={"proposed_adult_user_id": member_id, "current_password": "WrongPassword"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert bad_prop.status_code == 401

    # Proposing with correct password succeeds
    prop_res = admin_client.post(
        f"/api/v1/households/{hh_id}/children/{child_id}/guardians/propose",
        json={"proposed_adult_user_id": member_id, "current_password": "Password123"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert prop_res.status_code == 200

    # Member sees pending invitation with minimal info only
    pending_list = member_client.get(
        f"/api/v1/households/{hh_id}/guardian-invitations/pending"
    )
    assert pending_list.status_code == 200
    invitations = pending_list.json()["invitations"]
    assert len(invitations) == 1
    inv_id = invitations[0]["invitation_id"]
    assert invitations[0]["child_display_name"] == "Diya"
    assert invitations[0]["proposing_guardian_name"] == "Admin Two"
    assert "age_group" not in invitations[0]

    # Member accepts invitation
    accept_res = member_client.post(
        f"/api/v1/households/{hh_id}/guardian-invitations/{inv_id}/respond?accept=true",
        headers={"X-CSRF-Token": csrf_member},
    )
    assert accept_res.status_code == 200

    # Member is now an active guardian and can read detail
    detail = member_client.get(f"/api/v1/households/{hh_id}/children/{child_id}")
    assert detail.status_code == 200
    assert len(detail.json()["guardians"]) == 2


def test_last_guardian_relinquish_and_leave_protection(client: TestClient):
    """Sole active guardian cannot leave household or relinquish without archiving first."""
    guardian_client, csrf_g = create_user_session(
        "guardian_child3@example.com", "Guardian Three", "GuardianPass3"
    )
    hh_res = guardian_client.post(
        "/api/v1/households",
        json={"name": "Family Gamma", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_g},
    )
    hh_id = hh_res.json()["household"]["id"]

    # Add second admin so admin can leave without last-admin conflict
    inv_res = guardian_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_g},
    )
    admin2_client, csrf_a2 = create_user_session(
        "admin2_child3@example.com", "Admin 3.2", "AdminPass32"
    )
    admin2_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv_res.json()["token"]},
        headers={"X-CSRF-Token": csrf_a2},
    )
    admin2_id = guardian_client.get(f"/api/v1/households/{hh_id}/members").json()[
        "members"
    ][1]["user_id"]
    guardian_client.post(
        f"/api/v1/households/{hh_id}/members/{admin2_id}/role",
        json={"new_role": "administrator", "current_password": "GuardianPass3"},
        headers={"X-CSRF-Token": csrf_g},
    )

    # Create child
    child_res = guardian_client.post(
        f"/api/v1/households/{hh_id}/children",
        json={
            "display_name": "Rohan",
            "age_group": "infant",
            "confirm_management": True,
        },
        headers={"X-CSRF-Token": csrf_g},
    )
    child_id = child_res.json()["child"]["id"]

    # Guardian tries to relinquish -> 409 Conflict (sole active guardian)
    rel_res = guardian_client.post(
        f"/api/v1/households/{hh_id}/children/{child_id}/guardians/relinquish",
        json={"current_password": "GuardianPass3"},
        headers={"X-CSRF-Token": csrf_g},
    )
    assert rel_res.status_code == 409
    assert "last active guardian" in rel_res.json()["detail"].lower()

    # Guardian tries to leave household -> 409 Conflict with helpful guidance
    leave_res = guardian_client.post(
        f"/api/v1/households/{hh_id}/leave",
        headers={"X-CSRF-Token": csrf_g},
    )
    assert leave_res.status_code == 409
    assert "sole active guardian" in leave_res.json()["detail"].lower()

    # Admin2 tries to remove guardian -> 409 Conflict with generic message (no leak)
    remove_res = admin2_client.post(
        f"/api/v1/households/{hh_id}/members/{guardian_client.get('/api/v1/auth/me').json()['user']['id']}/remove",
        json={"current_password": "AdminPass32"},
        headers={"X-CSRF-Token": csrf_a2},
    )
    assert remove_res.status_code == 409
    assert "active dependencies" in remove_res.json()["detail"].lower()
    assert "rohan" not in remove_res.json()["detail"].lower()

    # Once archived with reauth, leaving is permitted!
    archive_res = guardian_client.post(
        f"/api/v1/households/{hh_id}/children/{child_id}/archive",
        json={"current_password": "GuardianPass3", "version": 1},
        headers={"X-CSRF-Token": csrf_g},
    )
    assert archive_res.status_code == 200

    leave_success = guardian_client.post(
        f"/api/v1/households/{hh_id}/leave",
        headers={"X-CSRF-Token": csrf_g},
    )
    assert leave_success.status_code == 200


def test_privacy_preferences_isolation_and_concurrency(client: TestClient):
    """Privacy defaults are minimum disclosure; only owner can edit; version conflict detected."""
    user1_client, csrf_u1 = create_user_session(
        "privacy1@example.com", "Privacy One", "PassPrivacy1"
    )
    hh_res = user1_client.post(
        "/api/v1/households",
        json={"name": "Family Delta", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_u1},
    )
    hh_id = hh_res.json()["household"]["id"]

    inv_res = user1_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_u1},
    )
    user2_client, csrf_u2 = create_user_session(
        "privacy2@example.com", "Privacy Two", "PassPrivacy2"
    )
    user2_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv_res.json()["token"]},
        headers={"X-CSRF-Token": csrf_u2},
    )
    u2_id = user1_client.get(f"/api/v1/households/{hh_id}/members").json()["members"][
        1
    ]["user_id"]

    # Check default preferences: private, matching false, busy_time false
    pref_res = user1_client.get(f"/api/v1/households/{hh_id}/privacy-preferences")
    assert pref_res.status_code == 200
    pref = pref_res.json()
    assert pref["detail_visibility"] == "private"
    assert pref["allow_matching"] is False
    assert pref["allow_busy_time"] is False
    assert pref["version"] == 1

    # Update preferences to selected_adults with user2
    update_res = user1_client.put(
        f"/api/v1/households/{hh_id}/privacy-preferences",
        json={
            "detail_visibility": "selected_adults",
            "allow_matching": True,
            "allow_busy_time": False,
            "selected_adult_ids": [u2_id],
            "version": 1,
        },
        headers={"X-CSRF-Token": csrf_u1},
    )
    assert update_res.status_code == 200
    assert update_res.json()["version"] == 2
    assert update_res.json()["allow_matching"] is True

    # Stale version update fails with 409 Conflict
    stale_res = user1_client.put(
        f"/api/v1/households/{hh_id}/privacy-preferences",
        json={
            "detail_visibility": "household",
            "allow_matching": False,
            "allow_busy_time": False,
            "selected_adult_ids": [],
            "version": 1,
        },
        headers={"X-CSRF-Token": csrf_u1},
    )
    assert stale_res.status_code == 409
