"""
Local helper to privately generate `.env.vercel.local` for Vercel Production import.
Never prints secret values or modifies local `.env` / `backend/.env`.
"""

from __future__ import annotations

import getpass
import secrets
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TARGET_FILE = REPO_ROOT / ".env.vercel.local"


def _is_placeholder(val: str) -> bool:
    low = val.strip().lower()
    return not low or "replace" in low or low in {"changeme", "placeholder", "none", "null"}


def _read_existing_secret_key() -> str | None:
    if not TARGET_FILE.exists():
        return None
    for line in TARGET_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("SECRET_KEY="):
            val = line.split("=", 1)[1].strip()
            if not _is_placeholder(val) and len(val) >= 32:
                return val
    return None


def main() -> int:
    print("Preparing .env.vercel.local (secret values are never echoed or logged).")

    db_url = getpass.getpass("Neon pooled DATABASE_URL (postgres://...): ").strip()
    if _is_placeholder(db_url) or not db_url.startswith(("postgres://", "postgresql://")):
        print("Error: DATABASE_URL must be a valid postgres:// or postgresql:// URL.")
        return 1

    gemini_key = getpass.getpass("GEMINI_API_KEY: ").strip()
    if _is_placeholder(gemini_key):
        print("Error: GEMINI_API_KEY cannot be blank or a placeholder.")
        return 1

    origin = input("FRONTEND_ORIGIN (e.g. https://breathewise-clean-demo.vercel.app): ").strip().rstrip("/")
    if _is_placeholder(origin) or not origin.startswith("https://"):
        print("Error: FRONTEND_ORIGIN must start with https://.")
        return 1

    existing_secret = _read_existing_secret_key()
    secret_prompt = (
        "SECRET_KEY (leave blank to preserve existing valid secret): "
        if existing_secret
        else "SECRET_KEY (leave blank to auto-generate 48-byte secret): "
    )
    secret_key = getpass.getpass(secret_prompt).strip()
    if not secret_key:
        if existing_secret:
            secret_key = existing_secret
            print("Preserved existing SECRET_KEY from .env.vercel.local.")
        else:
            secret_key = secrets.token_urlsafe(48)
            print("Generated a new 48-byte URL-safe SECRET_KEY.")
    elif _is_placeholder(secret_key) or len(secret_key) < 32:
        print("Error: SECRET_KEY must be at least 32 characters.")
        return 1

    lines = [
        "APP_ENV=production",
        "PASSWORD_MIN_LENGTH=15",
        f"SECRET_KEY={secret_key}",
        "COOKIE_SECURE=true",
        "COOKIE_SAMESITE=lax",
        f"FRONTEND_ORIGIN={origin}",
        f"DATABASE_URL={db_url}",
        "LLM_PROVIDER=gemini",
        "AI_INTERPRETATION_ENABLED=true",
        "GEMINI_ENABLED=true",
        "GEMINI_MODEL=gemini-3.8-flash",
        f"GEMINI_API_KEY={gemini_key}",
        "GEMINI_THINKING_LEVEL=low",
        "MOONSHINE_ENABLED=false",
        "KOKORO_ENABLED=false",
        "RETENTION_CLEANUP_ENABLED=false",
        "VITE_VOICE_ENABLED=false",
        "VITE_PASSWORD_MIN_LENGTH=15",
        "",
    ]
    TARGET_FILE.write_text("\n".join(lines), encoding="utf-8")
    TARGET_FILE.chmod(0o600)
    print(f"Wrote {TARGET_FILE.name} (mode 0600). Ready for single initial Vercel Production import.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
