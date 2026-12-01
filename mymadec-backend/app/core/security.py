from __future__ import annotations

import hashlib
import hmac
import secrets
import string
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import bcrypt as _bcrypt
import jwt
from jwt import PyJWTError as JWTError

from app.core.config import settings

ALGORITHM = "HS256"


# ── Password helpers ──────────────────────────────────────────────────────────

def _bcrypt_input(plain: str) -> bytes:
    # bcrypt only uses 72 bytes; newer releases raise instead of truncating.
    return plain.encode()[:72]


def hash_password(plain: str) -> str:
    return _bcrypt.hashpw(_bcrypt_input(plain), _bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return _bcrypt.checkpw(_bcrypt_input(plain), hashed.encode())


# Compared against when the account does not exist, so timing does not reveal it.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def verify_dummy_password(plain: str) -> None:
    verify_password(plain, _DUMMY_HASH)


def generate_password(length: int = 12) -> str:
    """Generate a secure random password: uppercase + lowercase + digits + symbols."""
    alphabet = string.ascii_letters + string.digits + "!@#$%&*"
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        # Ensure at least one of each type
        if (
            any(c.isupper() for c in password)
            and any(c.islower() for c in password)
            and any(c.isdigit() for c in password)
            and any(c in "!@#$%&*" for c in password)
        ):
            return password


# ── Token helpers ─────────────────────────────────────────────────────────────

def create_access_token(subject: Any, extra: Optional[dict] = None) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    payload = {"sub": str(subject), "exp": expire, "type": "access"}
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def create_refresh_token(subject: Any, session_id: str, jti: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    payload = {
        "sub": str(subject), "exp": expire, "type": "refresh",
        "sid": session_id, "jti": jti,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)


def new_token_id() -> str:
    return str(uuid.uuid4())


def decode_token(token: str) -> dict:
    """Raises JWTError on invalid/expired tokens."""
    return jwt.decode(
        token, settings.SECRET_KEY, algorithms=[ALGORITHM],
        options={"require": ["exp", "sub"]},
    )


def generate_reset_token() -> str:
    """Generate a URL-safe random token for password reset."""
    return secrets.token_urlsafe(32)


def generate_service_token() -> str:
    """Generate a secure token for ETL service authentication."""
    return secrets.token_urlsafe(48)


# ── Service-token helpers (HMAC-SHA256, fast for ETL hot path) ────────────────

def hash_service_token(plain: str) -> str:
    """One-way SHA-256 hash of a service token for storage."""
    return hashlib.sha256(plain.encode()).hexdigest()


def verify_service_token(plain: str, stored_hash: str) -> bool:
    """Constant-time comparison to prevent timing attacks."""
    return hmac.compare_digest(
        hashlib.sha256(plain.encode()).hexdigest(),
        stored_hash,
    )
