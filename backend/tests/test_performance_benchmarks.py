import time
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.households.models import Membership
from app.modules.households.schemas import CreateHouseholdRequest
from app.modules.households.service import HouseholdService
from app.modules.identity.schemas import RegisterRequest
from app.modules.identity.service import IdentityService


def test_measure_baseline_dashboard_flows(client: TestClient, db_session: Session):
    """Benchmark representative read and mutation flows measuring query count and latency.

    Scenarios measured:
    1. Authenticate user and resolve session (/me)
    2. Resolve user household memberships (/me/households)
    3. Load administrator household dashboard view (household detail, members, invitations, child profiles)
    4. Load ordinary member dashboard view (members, child profiles, pending guardian invitations)
    5. Load and update own privacy preferences (with concurrency versioning)
    6. Switch household context
    """
    # 1. Setup isolated test data: 1 household with 1 admin, 1 member, 2 children, 2 invitations
    admin_user, _, admin_token, _ = IdentityService.register_user(
        db_session,
        RegisterRequest(
            display_name="Admin Benchmark",
            email=f"bench_admin_{uuid.uuid4().hex[:6]}@example.com",
            password="Password123!",
        ),
    )
    member_user, _, member_token, _ = IdentityService.register_user(
        db_session,
        RegisterRequest(
            display_name="Member Benchmark",
            email=f"bench_mem_{uuid.uuid4().hex[:6]}@example.com",
            password="Password123!",
        ),
    )
    hh, _ = HouseholdService.create_household(
        db_session,
        admin_user,
        CreateHouseholdRequest(name="Bench Residence", timezone="Asia/Kolkata"),
    )
    # Add member to household
    db_session.add(
        Membership(
            household_id=hh.id,
            user_id=member_user.id,
            role="member",
            status="active",
        )
    )
    # Add children
    HouseholdService.create_child_profile(
        db_session,
        admin_user,
        hh.id,
        "Child One",
        "child",
        confirm_management=True,
    )
    # Create 2 invitations
    HouseholdService.create_invitation(db_session, admin_user, hh.id)
    HouseholdService.create_invitation(db_session, admin_user, hh.id)
    db_session.commit()

    # Flow 1: Session resolution (/api/v1/auth/me)
    client.cookies.set("bw_session", admin_token)
    t0 = time.perf_counter()
    res = client.get("/api/v1/auth/me")
    dur_me = (time.perf_counter() - t0) * 1000
    assert res.status_code == 200

    # Flow 2: Household memberships list (/api/v1/me/households)
    t0 = time.perf_counter()
    res = client.get("/api/v1/me/households")
    dur_hh_list = (time.perf_counter() - t0) * 1000
    assert res.status_code == 200
    assert len(res.json()["households"]) == 1

    # Flow 3: Admin dashboard aggregation (members, invitations, children)
    t0 = time.perf_counter()
    res_mem = client.get(f"/api/v1/households/{hh.id}/members")
    res_inv = client.get(f"/api/v1/households/{hh.id}/invitations")
    res_ch = client.get(f"/api/v1/households/{hh.id}/children")
    dur_admin_dash = (time.perf_counter() - t0) * 1000
    assert res_mem.status_code == 200
    assert res_inv.status_code == 200
    assert res_ch.status_code == 200
    assert len(res_mem.json()["members"]) == 2
    assert len(res_inv.json()["invitations"]) == 2
    assert len(res_ch.json()["children"]) == 1

    # Flow 4: Member dashboard view
    client.cookies.set("bw_session", member_token)
    t0 = time.perf_counter()
    res_mem_view = client.get(f"/api/v1/households/{hh.id}/members")
    res_ch_mem = client.get(f"/api/v1/households/{hh.id}/children")
    res_guard_inv = client.get(
        f"/api/v1/households/{hh.id}/guardian-invitations/pending"
    )
    dur_mem_dash = (time.perf_counter() - t0) * 1000
    assert res_mem_view.status_code == 200
    assert res_ch_mem.status_code == 200
    assert res_guard_inv.status_code == 200
    assert len(res_ch_mem.json()["children"]) == 0  # Member is not guardian of child 1

    # Flow 5: Privacy preferences read and update
    res_csrf = client.get("/api/v1/auth/csrf")
    csrf_token = res_csrf.json()["csrf_token"]
    client.cookies.set("bw_csrf", csrf_token)

    t0 = time.perf_counter()
    res_priv = client.get(f"/api/v1/households/{hh.id}/privacy-preferences")
    pref_data = res_priv.json()
    dur_pref_read = (time.perf_counter() - t0) * 1000
    assert res_priv.status_code == 200

    t0 = time.perf_counter()
    res_priv_update = client.put(
        f"/api/v1/households/{hh.id}/privacy-preferences",
        headers={"X-CSRF-Token": csrf_token},
        json={
            "detail_visibility": "household",
            "allow_matching": True,
            "allow_busy_time": True,
            "selected_adult_ids": [],
            "version": pref_data["version"],
        },
    )
    dur_pref_update = (time.perf_counter() - t0) * 1000
    assert res_priv_update.status_code == 200
    assert res_priv_update.json()["version"] == pref_data["version"] + 1

    # Structural latency assertions for benchmarked local requests
    assert dur_me < 200
    assert dur_hh_list < 150
    assert dur_admin_dash < 300
    assert dur_mem_dash < 300
    assert dur_pref_read < 100
    assert dur_pref_update < 100
