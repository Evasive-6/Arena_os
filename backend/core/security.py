"""Password hashing, JWT issuance, and refresh token rotation with family revocation."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from jose import JWTError, jwt
from redis.asyncio import Redis

from core.config import get_settings

_password_hasher = PasswordHasher()


class TokenError(Exception):
    """Raised when a token is invalid, expired, or reused."""


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_access_token(user_id: str, role: str) -> str:
    """Create a short-lived JWT access token."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(
    user_id: str,
    role: str,
    family_id: str | None = None,
) -> tuple[str, str, str]:
    """Create a refresh JWT and return (token, jti, family_id)."""
    settings = get_settings()
    now = datetime.now(UTC)
    jti = str(uuid.uuid4())
    fam = family_id or str(uuid.uuid4())
    payload: dict[str, Any] = {
        "sub": user_id,
        "role": role,
        "type": "refresh",
        "jti": jti,
        "family_id": fam,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.refresh_token_expire_days)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, fam


def create_ws_token(user_id: str, tournament_id: str) -> str:
    """Create a short-lived token scoped for WebSocket authentication."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": user_id,
        "tournament_id": tournament_id,
        "type": "ws",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.ws_token_expire_seconds)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: str | None = None) -> dict[str, Any]:
    """Decode and validate a JWT, optionally enforcing token type."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError as exc:
        raise TokenError("Invalid or expired token") from exc

    if expected_type is not None and payload.get("type") != expected_type:
        raise TokenError(f"Expected {expected_type} token")
    if not payload.get("sub"):
        raise TokenError("Token missing subject")
    return payload


def _family_key(family_id: str) -> str:
    return f"auth:refresh_family:{family_id}"


async def store_refresh_jti(redis: Redis, family_id: str, jti: str) -> None:
    """Persist the active refresh token JTI for a token family."""
    ttl_seconds = get_settings().refresh_token_expire_days * 86400
    await redis.set(_family_key(family_id), jti, ex=ttl_seconds)


async def rotate_refresh_jti(
    redis: Redis,
    user_id: str,
    role: str,
    family_id: str,
    presented_jti: str,
) -> tuple[str, str, str]:
    """Verify and rotate a refresh token JTI; revoke entire family on reuse."""
    key = _family_key(family_id)
    active_jti = await redis.get(key)
    if active_jti is None or active_jti != presented_jti:
        # Reuse or unknown family: revoke immediately to protect account.
        await redis.delete(key)
        raise TokenError("Refresh token revoked or reused")

    new_token, new_jti, fam = create_refresh_token(user_id, role, family_id=family_id)
    await store_refresh_jti(redis, fam, new_jti)
    return new_token, new_jti, fam


async def revoke_refresh_family(redis: Redis, family_id: str) -> None:
    """Revoke a refresh token family (used on logout)."""
    await redis.delete(_family_key(family_id))
