"""Authentication routes: register, login, refresh, logout."""

from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from core.database import get_database, get_redis
from core.rate_limit import RateLimiter
from schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPairResponse,
)
from services.auth_service import login_user, logout_user, refresh_tokens, register_user

router = APIRouter(prefix="/auth", tags=["auth"])

_register_limiter = RateLimiter(key_prefix="auth_register", max_requests=10, window_seconds=60)
_login_limiter = RateLimiter(key_prefix="auth_login", max_requests=15, window_seconds=60)


@router.post(
    "/register",
    response_model=TokenPairResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_register_limiter)],
)
async def register(
    payload: RegisterRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> TokenPairResponse:
    """Register a new player or organizer account."""
    return await register_user(db, redis, payload)


@router.post(
    "/login",
    response_model=TokenPairResponse,
    dependencies=[Depends(_login_limiter)],
)
async def login(
    payload: LoginRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> TokenPairResponse:
    """Authenticate with email and password."""
    return await login_user(db, redis, payload)


@router.post("/refresh", response_model=TokenPairResponse)
async def refresh(
    payload: RefreshRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> TokenPairResponse:
    """Rotate a refresh token and return a new token pair."""
    return await refresh_tokens(db, redis, payload.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    payload: LogoutRequest,
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> None:
    """Revoke the active refresh token family."""
    await logout_user(redis, payload.refresh_token)
