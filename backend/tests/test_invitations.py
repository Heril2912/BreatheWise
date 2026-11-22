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


def test_invitation_lifecycle_create_list_revoke(client: TestClient):
    """Administrator can create an invitation, list metadata (no raw token), and revoke it."""
    admin_client, csrf_admin = create_user_session("admin1@example.com", "Admin One")
    create_hh = admin_client.post(
        "/api/v1/households",
        json={"name": "Alpha Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = create_hh.json()["household"]["id"]

    # Create invitation
    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert inv_res.status_code == 200
    inv_data = inv_res.json()
    raw_token = inv_data["token"]
    inv_id = inv_data["id"]
    assert len(raw_token) >= 32
    assert inv_data["role"] == "member"

    # List invitations
    list_res = admin_client.get(f"/api/v1/households/{hh_id}/invitations")
    assert list_res.status_code == 200
    inv_list = list_res.json()["invitations"]
    assert len(inv_list) == 1
    assert inv_list[0]["id"] == inv_id
    assert inv_list[0]["status"] == "pending"
    # Full token must NOT be in list response
    assert "token" not in inv_list[0]

    # Revoke invitation
    revoke_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations/{inv_id}/revoke",
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert revoke_res.status_code == 200

    # List again -> status revoked
    list_res_2 = admin_client.get(f"/api/v1/households/{hh_id}/invitations")
    assert list_res_2.json()["invitations"][0]["status"] == "revoked"

    # Reviewing revoked token fails
    rev_check = admin_client.post(
        "/api/v1/household-invitations/review",
        json={"token": raw_token},
    )
    assert rev_check.status_code == 404


def test_ordinary_member_denied_admin_operations(
    client: TestClient, db_session: Session
):
    """Ordinary members and non-members cannot create invitations or administer members."""
    admin_client, csrf_admin = create_user_session("admin2@example.com", "Admin Two")
    create_hh = admin_client.post(
        "/api/v1/households",
        json={"name": "Beta Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = create_hh.json()["household"]["id"]

    # Create invitation and accept as ordinary member
    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    token = inv_res.json()["token"]

    member_client, csrf_member = create_user_session(
        "member2@example.com", "Member Two"
    )
    accept_res = member_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": token},
        headers={"X-CSRF-Token": csrf_member},
    )
    assert accept_res.status_code == 200
    assert accept_res.json()["current_membership"]["role"] == "member"

    # Ordinary member tries to create invitation -> 403 Forbidden
    member_create_inv = member_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_member},
    )
    assert member_create_inv.status_code == 403

    # Ordinary member tries to list invitations -> 403 Forbidden
    member_list_inv = member_client.get(f"/api/v1/households/{hh_id}/invitations")
    assert member_list_inv.status_code == 403


def test_invitation_review_and_explicit_acceptance(client: TestClient):
    """Reviewing displays safe metadata only; acceptance joins as member."""
    admin_client, csrf_admin = create_user_session("admin3@example.com", "Admin Three")
    create_hh = admin_client.post(
        "/api/v1/households",
        json={"name": "Gamma Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = create_hh.json()["household"]["id"]

    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    token = inv_res.json()["token"]

    user_client, csrf_user = create_user_session("user3@example.com", "User Three")

    # Review invitation
    rev_res = user_client.post(
        "/api/v1/household-invitations/review",
        json={"token": token},
    )
    assert rev_res.status_code == 200
    rev_data = rev_res.json()
    assert rev_data["household_name"] == "Gamma Household"
    assert rev_data["role_offered"] == "member"
    assert "email" not in rev_data
    assert "members" not in rev_data

    # Accept invitation
    accept_res = user_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": token},
        headers={"X-CSRF-Token": csrf_user},
    )
    assert accept_res.status_code == 200
    assert accept_res.json()["household"]["name"] == "Gamma Household"
    assert accept_res.json()["current_membership"]["role"] == "member"
    assert accept_res.json()["already_member"] is False

    # Second acceptance by another user fails (single-use)
    other_client, csrf_other = create_user_session("other3@example.com", "Other Three")
    other_accept = other_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": token},
        headers={"X-CSRF-Token": csrf_other},
    )
    assert other_accept.status_code == 400


def test_existing_member_does_not_consume_unused_invitation(client: TestClient):
    """An already active member accepting an invitation gets already_member=True without consuming it."""
    admin_client, csrf_admin = create_user_session("admin4@example.com", "Admin Four")
    create_hh = admin_client.post(
        "/api/v1/households",
        json={"name": "Delta Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = create_hh.json()["household"]["id"]

    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    token = inv_res.json()["token"]

    # Admin is already active member of Delta Household
    accept_res = admin_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": token},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert accept_res.status_code == 200
    assert accept_res.json()["already_member"] is True

    # Token is still unconsumed! Another user can accept it
    user_client, csrf_user = create_user_session("user4@example.com", "User Four")
    user_accept = user_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": token},
        headers={"X-CSRF-Token": csrf_user},
    )
    assert user_accept.status_code == 200
    assert user_accept.json()["already_member"] is False


def test_reactivation_gives_ordinary_member_role(
    client: TestClient, db_session: Session
):
    """Reactivating an inactive former administrator always grants ordinary member role."""
    admin_client, csrf_admin = create_user_session(
        "admin5@example.com", "Admin Five", "Password123"
    )
    create_hh = admin_client.post(
        "/api/v1/households",
        json={"name": "Epsilon Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = create_hh.json()["household"]["id"]

    # Create second admin so admin5 can be made inactive
    user_client, csrf_user = create_user_session("user5@example.com", "User Five")
    inv_res = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_admin},
    )
    user_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv_res.json()["token"]},
        headers={"X-CSRF-Token": csrf_user},
    )
    user5_id = admin_client.get(f"/api/v1/households/{hh_id}/members").json()[
        "members"
    ][1]["user_id"]

    # Promote user5 to admin
    promote_res = admin_client.post(
        f"/api/v1/households/{hh_id}/members/{user5_id}/role",
        json={"new_role": "administrator", "current_password": "Password123"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert promote_res.status_code == 200

    # Now admin5 leaves / becomes inactive
    leave_res = admin_client.post(
        f"/api/v1/households/{hh_id}/leave",
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert leave_res.status_code == 200

    # User5 creates an invitation
    inv_res_2 = user_client.post(
        f"/api/v1/households/{hh_id}/invitations",
        headers={"X-CSRF-Token": csrf_user},
    )
    assert inv_res_2.status_code == 200
    token_2 = inv_res_2.json()["token"]

    # Admin5 accepts invitation -> reactivated as ordinary member
    rejoin_res = admin_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": token_2},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert rejoin_res.status_code == 200
    assert rejoin_res.json()["current_membership"]["role"] == "member"


def test_member_role_changes_and_last_admin_protection(client: TestClient):
    """Promoting, demoting, and last-administrator protection."""
    admin_client, csrf_admin = create_user_session(
        "admin6@example.com", "Admin Six", "PassAdmin6"
    )
    create_hh = admin_client.post(
        "/api/v1/households",
        json={"name": "Zeta Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = create_hh.json()["household"]["id"]

    # Admin tries to demote self as last admin -> 409 Conflict
    members = admin_client.get(f"/api/v1/households/{hh_id}/members").json()["members"]
    admin_id = members[0]["user_id"]
    demote_self = admin_client.post(
        f"/api/v1/households/{hh_id}/members/{admin_id}/role",
        json={"new_role": "member", "current_password": "PassAdmin6"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert demote_self.status_code == 409
    assert "last administrator" in demote_self.json()["detail"]

    # Admin tries to leave as last admin -> 409 Conflict
    leave_self = admin_client.post(
        f"/api/v1/households/{hh_id}/leave",
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert leave_self.status_code == 409
    assert "last administrator" in leave_self.json()["detail"]

    # Add member
    inv = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations", headers={"X-CSRF-Token": csrf_admin}
    ).json()
    member_client, csrf_m = create_user_session("member6@example.com", "Member Six")
    member_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv["token"]},
        headers={"X-CSRF-Token": csrf_m},
    )

    member_id = admin_client.get(f"/api/v1/households/{hh_id}/members").json()[
        "members"
    ][1]["user_id"]

    # Promote member to administrator
    promote_res = admin_client.post(
        f"/api/v1/households/{hh_id}/members/{member_id}/role",
        json={"new_role": "administrator", "current_password": "PassAdmin6"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert promote_res.status_code == 200

    # Now there are 2 administrators, so admin6 can be demoted
    demote_res = admin_client.post(
        f"/api/v1/households/{hh_id}/members/{admin_id}/role",
        json={"new_role": "member", "current_password": "PassAdmin6"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert demote_res.status_code == 200


def test_member_removal_and_leave(client: TestClient):
    """Removing member and leaving household revokes access but preserves account."""
    admin_client, csrf_admin = create_user_session(
        "admin7@example.com", "Admin Seven", "PassAdmin7"
    )
    create_hh = admin_client.post(
        "/api/v1/households",
        json={"name": "Eta Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    hh_id = create_hh.json()["household"]["id"]

    inv = admin_client.post(
        f"/api/v1/households/{hh_id}/invitations", headers={"X-CSRF-Token": csrf_admin}
    ).json()
    member_client, csrf_m = create_user_session("member7@example.com", "Member Seven")
    member_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv["token"]},
        headers={"X-CSRF-Token": csrf_m},
    )
    member_id = admin_client.get(f"/api/v1/households/{hh_id}/members").json()[
        "members"
    ][1]["user_id"]

    # Admin removes member
    remove_res = admin_client.post(
        f"/api/v1/households/{hh_id}/members/{member_id}/remove",
        json={"current_password": "PassAdmin7"},
        headers={"X-CSRF-Token": csrf_admin},
    )
    assert remove_res.status_code == 200

    # Member account still exists and can query /me
    me_res = member_client.get("/api/v1/auth/me")
    assert me_res.status_code == 200

    # Member no longer sees Eta Household
    hh_list = member_client.get("/api/v1/me/households").json()["households"]
    assert len(hh_list) == 0


def test_creator_authority_loss_invalidates_invitation(client: TestClient):
    """When creator loses administrator role, pending invitations are invalidated."""
    admin1_client, csrf_admin1 = create_user_session(
        "admin8_1@example.com", "Admin 8.1", "PassAdmin8"
    )
    create_hh = admin1_client.post(
        "/api/v1/households",
        json={"name": "Theta Household", "timezone": "Asia/Kolkata"},
        headers={"X-CSRF-Token": csrf_admin1},
    )
    hh_id = create_hh.json()["household"]["id"]

    # Add second admin
    inv1 = admin1_client.post(
        f"/api/v1/households/{hh_id}/invitations", headers={"X-CSRF-Token": csrf_admin1}
    ).json()
    admin2_client, csrf_admin2 = create_user_session(
        "admin8_2@example.com", "Admin 8.2", "PassAdmin8_2"
    )
    admin2_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": inv1["token"]},
        headers={"X-CSRF-Token": csrf_admin2},
    )
    admin2_id = admin1_client.get(f"/api/v1/households/{hh_id}/members").json()[
        "members"
    ][1]["user_id"]
    admin1_client.post(
        f"/api/v1/households/{hh_id}/members/{admin2_id}/role",
        json={"new_role": "administrator", "current_password": "PassAdmin8"},
        headers={"X-CSRF-Token": csrf_admin1},
    )

    # Admin 8.1 creates invitation
    inv_pending = admin1_client.post(
        f"/api/v1/households/{hh_id}/invitations", headers={"X-CSRF-Token": csrf_admin1}
    ).json()
    pending_token = inv_pending["token"]

    # Admin 8.1 leaves household
    admin1_client.post(
        f"/api/v1/households/{hh_id}/leave", headers={"X-CSRF-Token": csrf_admin1}
    )

    # Third user attempts to accept pending invitation created by departed admin
    user3_client, csrf_user3 = create_user_session("user8_3@example.com", "User 8.3")
    accept_attempt = user3_client.post(
        "/api/v1/household-invitations/accept",
        json={"token": pending_token},
        headers={"X-CSRF-Token": csrf_user3},
    )
    assert accept_attempt.status_code == 400
    assert (
        "revoked" in accept_attempt.json()["detail"]
        or "no longer valid" in accept_attempt.json()["detail"]
    )
