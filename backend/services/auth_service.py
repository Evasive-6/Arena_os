"""Authentication and user profile service layer."""

import uuid
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError
from redis.asyncio import Redis

from core.config import get_settings
from core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    revoke_refresh_family,
    rotate_refresh_jti,
    store_refresh_jti,
    verify_password,
)
from models.common import UserRole, utc_now
from schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenPairResponse,
    UserPublic,
    UserUpdateRequest,
)


def _to_user_public(doc: dict[str, Any]) -> UserPublic:
    return UserPublic(
        id=doc["id"],
        name=doc["name"],
        email=doc["email"],
        role=UserRole(doc["role"]),
        game_handles=doc.get("game_handles", {}),
        rating=int(doc.get("rating", 1000)),
        created_at=doc["created_at"],
    )


async def _issue_token_pair(redis: Redis, user_id: str, role: str) -> TokenPairResponse:
    settings = get_settings()
    access = create_access_token(user_id, role)
    refresh, jti, family_id = create_refresh_token(user_id, role)
    await store_refresh_jti(redis, family_id, jti)
    return TokenPairResponse(
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


async def register_user(
    db: AsyncIOMotorDatabase,
    redis: Redis,
    payload: RegisterRequest,
) -> TokenPairResponse:
    """Register a new player or organizer account and return initial token pair."""
    if payload.role == UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be self-registered.",
        )

    normalized_email = payload.email.lower().strip()
    existing = await db.users.find_one({"email": normalized_email})
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user_doc = {
        "id": str(uuid.uuid4()),
        "name": payload.name.strip(),
        "email": normalized_email,
        "password_hash": hash_password(payload.password),
        "role": payload.role.value,
        "game_handles": payload.game_handles,
        "rating": 1000,
        "is_active": True,
        "created_at": utc_now(),
    }
    try:
        await db.users.insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    return await _issue_token_pair(redis, user_doc["id"], user_doc["role"])


async def login_user(
    db: AsyncIOMotorDatabase,
    redis: Redis,
    payload: LoginRequest,
) -> TokenPairResponse:
    """Authenticate a user by email and password and issue a fresh token pair."""
    normalized_email = payload.email.lower().strip()
    user_doc = await db.users.find_one({"email": normalized_email})
    if user_doc is None or not verify_password(payload.password, user_doc["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user_doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended.",
        )
    return await _issue_token_pair(redis, user_doc["id"], user_doc["role"])


async def refresh_tokens(
    db: AsyncIOMotorDatabase,
    redis: Redis,
    refresh_token: str,
) -> TokenPairResponse:
    """Rotate a valid refresh token and issue a new access/refresh pair."""
    try:
        claims = decode_token(refresh_token, expected_type="refresh")
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    user_id = claims["sub"]
    family_id = claims.get("family_id")
    jti = claims.get("jti")
    if not family_id or not jti:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed refresh token.",
        )

    user_doc = await db.users.find_one({"id": user_id})
    if user_doc is None or not user_doc.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive.",
        )

    try:
        new_refresh, _new_jti, _fam = await rotate_refresh_jti(
            redis=redis,
            user_id=user_id,
            role=user_doc["role"],
            family_id=family_id,
            presented_jti=jti,
        )
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    settings = get_settings()
    return TokenPairResponse(
        access_token=create_access_token(user_id, user_doc["role"]),
        refresh_token=new_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
    )


async def logout_user(redis: Redis, refresh_token: str) -> None:
    """Revoke the refresh token family on logout."""
    try:
        claims = decode_token(refresh_token, expected_type="refresh")
    except TokenError:
        return
    family_id = claims.get("family_id")
    if family_id:
        await revoke_refresh_family(redis, family_id)


async def get_user_profile(db: AsyncIOMotorDatabase, user_id: str) -> UserPublic:
    """Fetch public profile for a user ID."""
    user_doc = await db.users.find_one({"id": user_id})
    if user_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _to_user_public(user_doc)


async def update_user_profile(
    db: AsyncIOMotorDatabase,
    user_id: str,
    payload: UserUpdateRequest,
) -> UserPublic:
    """Update mutable profile fields (name, game_handles) for the current user."""
    updates: dict[str, Any] = {}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.game_handles is not None:
        updates["game_handles"] = payload.game_handles

    if updates:
        await db.users.update_one({"id": user_id}, {"$set": updates})

    return await get_user_profile(db, user_id)
