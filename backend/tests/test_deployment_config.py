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
