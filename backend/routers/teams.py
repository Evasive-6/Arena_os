"""Team management routes."""

from typing import Any

from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.database import get_database
from core.deps import get_current_user
from schemas.team import TeamCreateRequest, TeamInviteRequest, TeamPublic, TeamUpdateRequest
from services.team_service import (
    accept_invite,
    create_team,
    get_team,
    invite_member,
    list_my_teams,
    remove_member,
    update_team,
)

router = APIRouter(prefix="/teams", tags=["teams"])


@router.post("", response_model=TeamPublic, status_code=status.HTTP_201_CREATED)
async def create_team_endpoint(
    payload: TeamCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TeamPublic:
    """Create a new team; authenticated user becomes captain."""
    return await create_team(db, current_user["id"], payload)


@router.get("/me", response_model=list[TeamPublic])
async def list_my_teams_endpoint(
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[TeamPublic]:
    """List teams the current user belongs to."""
    return await list_my_teams(db, current_user["id"])


@router.get("/{team_id}", response_model=TeamPublic)
async def get_team_endpoint(
    team_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TeamPublic:
    """Get a team by ID."""
    return await get_team(db, team_id)


@router.patch("/{team_id}", response_model=TeamPublic)
async def update_team_endpoint(
    team_id: str,
    payload: TeamUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TeamPublic:
    """Update a team (captain only)."""
    return await update_team(db, team_id, current_user["id"], payload)


@router.post("/{team_id}/invites", response_model=TeamPublic)
async def invite_member_endpoint(
    team_id: str,
    payload: TeamInviteRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TeamPublic:
    """Invite a player by email or username (captain only)."""
    return await invite_member(db, team_id, current_user["id"], payload)


@router.post("/{team_id}/invites/{user_id}/accept", response_model=TeamPublic)
async def accept_invite_endpoint(
    team_id: str,
    user_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TeamPublic:
    """Accept a pending team invite."""
    return await accept_invite(db, team_id, user_id, current_user["id"])


@router.delete("/{team_id}/members/{user_id}", response_model=TeamPublic)
async def remove_member_endpoint(
    team_id: str,
    user_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TeamPublic:
    """Remove a team member (captain or self-leave)."""
    return await remove_member(db, team_id, user_id, current_user["id"])
