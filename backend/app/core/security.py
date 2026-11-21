import hashlib
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Argon2id hasher with OWASP / industry recommended settings
# time_cost=3, memory_cost=65536 (64MB), parallelism=4
_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# Dummy hash for constant-time rejection of non-existent users
_DUMMY_HASH = _hasher.hash("breathewise_dummy_constant_time_sentinel_password")


def hash_password(password: str) -> str:
    """Hash password using Argon2id."""
    return _hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify password against Argon2id hash in constant time."""
    try:
        return _hasher.verify(hashed_password, password)
    except VerifyMismatchError, VerificationError, InvalidHashError:
        return False


def verify_dummy_password() -> None:
    """Perform a dummy verification to mitigate timing attacks when user is not found."""
    try:
        _hasher.verify(_DUMMY_HASH, "incorrect_dummy_password")
    except VerifyMismatchError, VerificationError, InvalidHashError:
        pass


def generate_session_token() -> str:
    """Generate 256 bits of cryptographically secure random session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    """Hash session token with SHA-256 for database storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_csrf_token() -> str:
    """Generate cryptographically secure CSRF token."""
    return secrets.token_urlsafe(32)


def normalize_recovery_code(code: str) -> str:
    """Normalize recovery code by removing dashes/whitespace and uppercasing."""
    return re.sub(r"[^A-Za-z0-9]", "", code).upper()


def format_recovery_code(raw_hex: str) -> str:
    """Format 16-hex-char string as XXXX-XXXX-XXXX-XXXX."""
    clean = raw_hex.upper()
    return f"{clean[0:4]}-{clean[4:8]}-{clean[8:12]}-{clean[12:16]}"


def generate_recovery_codes(count: int = 10) -> list[str]:
    """Generate a batch of 10 distinct recovery codes with 16 bytes of entropy each."""
    codes: list[str] = []
    seen: set[str] = set()
    while len(codes) < count:
        raw = secrets.token_hex(8).upper()
        formatted = format_recovery_code(raw)
        if formatted not in seen:
            seen.add(formatted)
            codes.append(formatted)
    return codes


def hash_recovery_code(code: str) -> str:
    """Hash normalized recovery code using Argon2id."""
    normalized = normalize_recovery_code(code)
    return _hasher.hash(normalized)


def verify_recovery_code(code: str, hashed_code: str) -> bool:
    """Verify normalized recovery code against stored Argon2id hash."""
    normalized = normalize_recovery_code(code)
    try:
        return _hasher.verify(hashed_code, normalized)
    except VerifyMismatchError, VerificationError, InvalidHashError:
        return False


def normalize_email(email: str) -> str:
    """Normalize email address to lowercase and trimmed string."""
    return email.strip().lower()
