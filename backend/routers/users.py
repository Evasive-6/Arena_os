"""Current-user profile routes."""

from typing import Any

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.database import get_database
from core.deps import get_current_user
from schemas.auth import UserPublic, UserUpdateRequest
from services.auth_service import get_user_profile, update_user_profile

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserPublic)
async def read_me(
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> UserPublic:
    """Return the authenticated user's profile."""
    return await get_user_profile(db, current_user["id"])


@router.patch("/me", response_model=UserPublic)
async def patch_me(
    payload: UserUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> UserPublic:
    """Update the authenticated user's name or game handles."""
    return await update_user_profile(db, current_user["id"], payload)
