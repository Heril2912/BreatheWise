
#!/usr/bin/env python3
"""
Ready-to-run local live verification script for BreatheWise conversational CRUD.
Requires PostgreSQL, Backend (default http://127.0.0.1:8000), and LM Studio running.
Usage:
  BW_TEST_EMAIL=you@example.com backend/.venv/bin/python tools/verify_live_crud.py [--base-url http://127.0.0.1:8000]
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
STARTUP_CMD = "cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000"
IST = ZoneInfo("Asia/Kolkata")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify BreatheWise live conversational CRUD loop."
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("BW_BACKEND_URL", DEFAULT_BASE_URL),
        help=f"Backend base URL (default: $BW_BACKEND_URL or {DEFAULT_BASE_URL})",
    )
    return parser.parse_args()


def preflight_check(client: httpx.Client, base_url: str) -> bool:
    """Verify backend connectivity before prompting for credentials."""
    try:
        resp = client.get("/health", timeout=5.0)
        if resp.status_code == 200:
            return True
        print(
            f"[preflight] Backend at {base_url}/health returned HTTP {resp.status_code}."
        )
        return False
    except httpx.ConnectError as exc:
        print(
            f"[preflight] Connection refused at {base_url}/health ({exc}).\n"
            f"Start the backend with:\n  {STARTUP_CMD}"
        )
        return False
    except httpx.TimeoutException as exc:
        print(
            f"[preflight] Connection timed out at {base_url}/health ({exc}).\n"
            f"Check that the backend is responsive or restart with:\n  {STARTUP_CMD}"
        )
        return False
    except httpx.RequestError as exc:
        print(
            f"[preflight] Request error reaching {base_url}/health ({exc}).\n"
            f"Start the backend with:\n  {STARTUP_CMD}"
        )
        return False


def main() -> int:
    args = parse_args()
    base_url = args.base_url.rstrip("/")
    print(f"Target backend: {base_url}")

    with httpx.Client(
        base_url=base_url,
        timeout=httpx.Timeout(45.0, connect=5.0),
        follow_redirects=False,
    ) as client:
        if not preflight_check(client, base_url):
            return 1

        email = os.getenv("BW_TEST_EMAIL") or input("BreatheWise email: ").strip()
        password = os.getenv("BW_TEST_PASSWORD") or getpass.getpass("Password: ")

        try:
            r = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
                timeout=10.0,
            )
        except httpx.RequestError as exc:
            print(f"[login] Request failed at {base_url}/api/v1/auth/login: {exc}")
            return 1

        if r.status_code != 200:
            print(f"[login] Failed ({r.status_code}): {r.text}")
            return 1

        csrf = client.cookies.get("bw_csrf", "")
        headers = {"X-CSRF-Token": csrf}

        me_resp = client.get("/api/v1/auth/me", timeout=10.0)
        me_resp.raise_for_status()
        active_hh = me_resp.json().get("active_household")
        if active_hh and active_hh.get("id"):
            hh_id = active_hh["id"]
        else:
            hh_create = client.post(
                "/api/v1/households",
                headers=headers,
                json={"name": "Live CRUD Household", "timezone": "Asia/Kolkata"},
                timeout=10.0,
            )
            hh_create.raise_for_status()
            hh_data = hh_create.json()
            hh_id = hh_data.get("id") or hh_data["household"]["id"]

        sess_resp = client.post(
            f"/api/v1/households/{hh_id}/assistant/conversations/sessions",
            headers=headers,
            json={"timezone": "Asia/Kolkata"},
            timeout=10.0,
        )
        sess_resp.raise_for_status()
        sess_data = sess_resp.json()
        sess_id = (
            sess_data.get("conversation_id")
            or sess_data.get("session_id")
            or sess_data["id"]
        )
        revision = sess_data.get("revision", 1)

        def send_turn(text: str, turn_id: str | None = None) -> dict:
            nonlocal revision
            resp = client.post(
                f"/api/v1/households/{hh_id}/assistant/conversations/sessions/{sess_id}/turns",
                headers=headers,
                json={
                    "text": text,
                    "turn_id": turn_id or uuid.uuid4().hex,
                    "expected_revision": revision,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            if "revision" in data:
                revision = data["revision"]
            else:
                revision += 1
            return data

        def apply_proposal(proposal_id: str, expected_revision: int = 1) -> dict:
            resp = client.post(
                f"/api/v1/households/{hh_id}/assistant/proposals/{proposal_id}/apply",
                headers=headers,
                json={"expected_revision": expected_revision},
                timeout=15.0,
            )
            resp.raise_for_status()
            return resp.json()

        unique_tag = uuid.uuid4().hex[:6]
        activity_name = f"YogaLive_{unique_tag}"
        tomorrow_ist = (datetime.now(IST) + timedelta(days=1)).date()

        # 1. Create tomorrow at 9 AM
        t1 = send_turn(f"add {activity_name} tomorrow morning at 9 a.m")
        print("Create turn:", t1.get("result_kind"), t1.get("message"))
        if not t1.get("proposal_id"):
            print("Expected proposal for create, got:", t1)
            return 1
        app1 = apply_proposal(t1["proposal_id"])
        created_id = app1["activity_id"]
        print(f"Created activity_id={created_id}")

        # 2. Update that same activity to 10 AM
        t2 = send_turn(f"Set {activity_name} tomorrow at 10 am")
        print("Update turn:", t2.get("result_kind"), t2.get("message"))
        if not t2.get("proposal_id"):
            print("Expected proposal for update, got:", t2)
            return 1
        app2 = apply_proposal(t2["proposal_id"])
        updated_id = app2["activity_id"]
        assert updated_id == created_id, f"ID changed: {created_id} -> {updated_id}"

        # 3. Read back using a fresh request and assert same ID, Asia/Kolkata 10:00, no duplicate
        active_after_update = client.get(
            f"/api/v1/households/{hh_id}/activities", timeout=10.0
        )
        active_after_update.raise_for_status()
        matches = [
            a
            for a in active_after_update.json().get("activities", [])
            if activity_name.lower() in (a.get("title") or "").lower()
        ]
        assert len(matches) == 1, f"Expected 1 matching record, found {len(matches)}: {matches}"
        assert matches[0]["id"] == created_id, f"Mismatched ID: {matches[0]['id']} != {created_id}"
        scheduled_dt = datetime.fromisoformat(matches[0]["scheduled_start"]).astimezone(IST)
        assert scheduled_dt.date() == tomorrow_ist and scheduled_dt.hour == 10 and scheduled_dt.minute == 0, (
            f"Expected tomorrow 10:00 IST, got {scheduled_dt.isoformat()}"
        )
        print(f"Readback verified: id={created_id}, scheduled_start={scheduled_dt.isoformat()}")

        # 4. Cancel the same activity
        t3_turn_id = uuid.uuid4().hex
        t3 = send_turn(f"Cancel {activity_name} for tomorrow", turn_id=t3_turn_id)
        print("Cancel turn:", t3.get("result_kind"), t3.get("message"))
        if not t3.get("proposal_id"):
            print("Expected proposal for cancel, got:", t3)
            return 1
        app3 = apply_proposal(t3["proposal_id"])
        assert app3["activity_id"] == created_id

        # 5. Replay acceptance using existing idempotency semantics (re-sending same turn_id)
        t3_replay = send_turn(f"Cancel {activity_name} for tomorrow", turn_id=t3_turn_id)
        assert t3_replay.get("proposal_id") == t3.get("proposal_id")

        # 6. Verify active list excludes cancelled
        active = client.get(f"/api/v1/households/{hh_id}/activities", timeout=10.0).json().get("activities", [])
        assert all(a["id"] != created_id for a in active), "Cancelled activity still in active list!"

        # 7. Verify cancelled filter includes it
        cancelled = client.get(
            f"/api/v1/households/{hh_id}/activities",
            params={"status": "cancelled"},
            timeout=10.0,
        ).json().get("activities", [])
        assert any(a["id"] == created_id for a in cancelled), "Cancelled activity missing from history!"

        print(
            f"SUCCESS: same activity_id={created_id} across create -> update (10:00 IST) -> cancel -> idempotent replay -> excluded from active list."
        )
        return 0


if __name__ == "__main__":
    sys.exit(main())
