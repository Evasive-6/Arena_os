"""Unit tests for password hashing, JWT rotation, and Redis rate limiting."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from core.rate_limit import RateLimiter
from core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    create_ws_token,
    decode_token,
    hash_password,
    revoke_refresh_family,
    rotate_refresh_jti,
    store_refresh_jti,
    verify_password,
)


class InMemoryRedis:
    """Minimal async Redis double for testing token family rotation."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: int | None = None) -> None:  # noqa: ARG002
        self.store[key] = value

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def delete(self, key: str) -> None:
        self.store.pop(key, None)


def test_argon2_password_hash_and_verify() -> None:
    pw = "ArenaOS_Str0ng!Pass"
    hashed = hash_password(pw)
    assert hashed != pw
    assert hashed.startswith("$argon2")
    assert verify_password(pw, hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_access_and_ws_tokens() -> None:
    access = create_access_token("user-1", "player")
    decoded = decode_token(access, expected_type="access")
    assert decoded["sub"] == "user-1"
    assert decoded["role"] == "player"

    with pytest.raises(TokenError):
        decode_token(access, expected_type="refresh")

    ws_tok = create_ws_token("user-1", "tourney-42")
    ws_decoded = decode_token(ws_tok, expected_type="ws")
    assert ws_decoded["tournament_id"] == "tourney-42"


@pytest.mark.asyncio
async def test_refresh_token_rotation_and_reuse_detection() -> None:
    redis = InMemoryRedis()
    tok1, jti1, fam = create_refresh_token("user-99", "organizer")
    await store_refresh_jti(redis, fam, jti1)

    # First rotation succeeds
    tok2, jti2, fam2 = await rotate_refresh_jti(redis, "user-99", "organizer", fam, jti1)
    assert fam2 == fam
    assert jti2 != jti1
    assert decode_token(tok2, expected_type="refresh")["jti"] == jti2

    # Reusing old jti1 triggers family revocation
    with pytest.raises(TokenError, match="revoked or reused"):
        await rotate_refresh_jti(redis, "user-99", "organizer", fam, jti1)

    # Even the newer jti2 is now invalidated because the family was revoked
    with pytest.raises(TokenError, match="revoked or reused"):
        await rotate_refresh_jti(redis, "user-99", "organizer", fam, jti2)


@pytest.mark.asyncio
async def test_revoke_refresh_family_on_logout() -> None:
    redis = InMemoryRedis()
    _tok, jti, fam = create_refresh_token("user-7", "player")
    await store_refresh_jti(redis, fam, jti)
    await revoke_refresh_family(redis, fam)

    with pytest.raises(TokenError):
        await rotate_refresh_jti(redis, "user-7", "player", fam, jti)


@pytest.mark.asyncio
async def test_rate_limiter_blocks_when_exceeded() -> None:
    limiter = RateLimiter(key_prefix="login", max_requests=3, window_seconds=60)
    request = MagicMock()
    request.client.host = "127.0.0.1"

    pipe = MagicMock()
    pipe.execute = AsyncMock(side_effect=[[0, 0, 1, True], [0, 2, 1, True], [0, 3, 1, True]])
    redis = MagicMock()
    redis.pipeline.return_value = pipe

    await limiter(request, redis)
    await limiter(request, redis)

    with pytest.raises(HTTPException) as exc_info:
        await limiter(request, redis)
    assert exc_info.value.status_code == 429
    assert exc_info.value.headers["Retry-After"] == "60"
