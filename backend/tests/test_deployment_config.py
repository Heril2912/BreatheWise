"""
Focused checks for Vercel + Neon deployment configuration and URL normalization.
"""

from __future__ import annotations

import json
from pathlib import Path

from app.core.database import normalize_psycopg_url


def test_normalize_psycopg_url_converts_neon_schemes():
    neon_pooled = "postgres://user:pass@ep-cool-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require"
    parsed = normalize_psycopg_url(neon_pooled)
    assert parsed.drivername == "postgresql+psycopg"
    assert parsed.host == "ep-cool-pooler.us-east-2.aws.neon.tech"
    assert parsed.query["sslmode"] == "require"

    pg_std = "postgresql://user:pass@ep-cool.us-east-2.aws.neon.tech/neondb"
    parsed_std = normalize_psycopg_url(pg_std)
    assert parsed_std.drivername == "postgresql+psycopg"


def test_vercel_config_files_are_valid_and_route_api_before_spa():
    repo_root = Path(__file__).resolve().parent.parent.parent
    root_cfg = json.loads((repo_root / "vercel.json").read_text(encoding="utf-8"))
    assert root_cfg["services"]["backend"]["entrypoint"] == "app/main.py"
    assert root_cfg["services"]["frontend"]["framework"] == "vite"

    rewrites = root_cfg["rewrites"]
    api_idx = next(i for i, r in enumerate(rewrites) if r["source"] == "/api/(.*)")
    spa_idx = next(i for i, r in enumerate(rewrites) if r["source"] == "/(.*)")
    assert api_idx < spa_idx

    fe_cfg = json.loads((repo_root / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    assert fe_cfg["rewrites"] == [{"source": "/(.*)", "destination": "/index.html"}]


def test_lifespan_skips_transcription_cleanup_when_moonshine_disabled(monkeypatch):
    import asyncio

    from app import main as main_mod

    called = False

    def _fake_cleanup():
        nonlocal called
        called = True
        return 0

    monkeypatch.setattr(main_mod, "cleanup_stale_temp_dirs", _fake_cleanup)
    monkeypatch.setattr(main_mod.settings, "MOONSHINE_ENABLED", False)
    monkeypatch.setattr(main_mod.settings, "RETENTION_CLEANUP_ENABLED", False)

    async def _run():
        async with main_mod.lifespan(main_mod.app):
            pass

    asyncio.run(_run())
    assert called is False


def test_verify_csrf_normalizes_configured_origin_and_rejects_untrusted(monkeypatch):
    from fastapi import HTTPException
    from starlette.requests import Request

    from app.modules.identity import router as id_router

    monkeypatch.setattr(
        id_router.settings,
        "FRONTEND_ORIGIN",
        "https://breathewise-clean-demo.vercel.app/",
    )

    def _make_request(origin: str) -> Request:
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/test",
            "headers": [
                (b"origin", origin.encode()),
                (b"cookie", b"bw_csrf=tok123"),
            ],
        }
        return Request(scope)

    # Allowed canonical origin passes
    id_router.verify_csrf(_make_request("https://breathewise-clean-demo.vercel.app"), x_csrf_token="tok123")

    # Untrusted origin is rejected
    import pytest

    with pytest.raises(HTTPException) as exc_info:
        id_router.verify_csrf(_make_request("https://evil.example.com"), x_csrf_token="tok123")
    assert exc_info.value.status_code == 403
    assert exc_info.value.detail == "Cross-origin request rejected."
