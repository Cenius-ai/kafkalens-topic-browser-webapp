"""Password hashing and session tokens.

Passwords are stored as PBKDF2-SHA256 digests with a per-user random salt (standard
library only, no third-party crypto). Sessions are opaque 256-bit tokens kept in the
``sessions`` table; the cookie carries only the token, never a signed payload.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

PBKDF2_ITERATIONS = 240_000
_HASH_NAME = "sha256"
SALT_BYTES = 16


def hash_password(password: str, *, salt_hex: str | None = None) -> tuple[str, str]:
    """Return ``(hash_hex, salt_hex)`` for a password, generating a salt by default."""
    salt = salt_hex or secrets.token_hex(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        _HASH_NAME, password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
    )
    return digest.hex(), salt


def verify_password(password: str, stored_hash: str, salt_hex: str) -> bool:
    """Constant-time comparison of a candidate password against the stored digest."""
    try:
        candidate, _ = hash_password(password, salt_hex=salt_hex)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, stored_hash)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


_DUMMY_SALT = "00112233445566778899aabbccddeeff"
_DUMMY_HASH, _ = hash_password("kafkalens-dummy-password", salt_hex=_DUMMY_SALT)


def dummy_credentials() -> tuple[str, str]:
    """Fixed digest/salt pair used to equalise timing when no user matches."""
    return _DUMMY_HASH, _DUMMY_SALT
