"""Tournament CRUD, registration, start, and bracket routes."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from core.database import get_database, get_redis
from core.deps import get_current_user, require_organizer
from models.common import TournamentStatus, UserRole
from schemas.tournament import (
    BracketViewResponse,
    TournamentCreateRequest,
    TournamentListResponse,
    TournamentPublic,
    TournamentRegisterRequest,
    TournamentRegistrationResult,
    TournamentUpdateRequest,
)
from services.tournament_service import (
    create_tournament,
    get_tournament,
    get_tournament_bracket,
    list_tournaments,
    register_team_for_tournament,
    start_tournament,
    update_tournament,
)

router = APIRouter(prefix="/tournaments", tags=["tournaments"])


@router.post("", response_model=TournamentPublic, status_code=status.HTTP_201_CREATED)
async def create_tournament_endpoint(
    payload: TournamentCreateRequest,
    current_user: dict[str, Any] = Depends(require_organizer),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TournamentPublic:
    """Create a tournament in draft status (organizer/admin only)."""
    return await create_tournament(db, current_user["id"], payload)


@router.get("", response_model=TournamentListResponse)
async def list_tournaments_endpoint(
    game: str | None = None,
    status_filter: TournamentStatus | None = Query(default=None, alias="status"),  # noqa: B008
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> TournamentListResponse:
    """List tournaments with optional game, status, and date filters."""
    return await list_tournaments(db, game, status_filter, date_from, date_to, page, limit)


@router.get("/{tournament_id}", response_model=TournamentPublic)
async def get_tournament_endpoint(
    tournament_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> TournamentPublic:
    """Get tournament details."""
    return await get_tournament(db, tournament_id, redis=redis)


@router.patch("/{tournament_id}", response_model=TournamentPublic)
async def update_tournament_endpoint(
    tournament_id: str,
    payload: TournamentUpdateRequest,
    current_user: dict[str, Any] = Depends(require_organizer),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> TournamentPublic:
    """Update a tournament (organizer owner or admin)."""
    is_admin = current_user["role"] == UserRole.ADMIN.value
    return await update_tournament(
        db,
        tournament_id,
        current_user["id"],
        is_admin,
        payload,
        redis=redis,
    )


@router.post("/{tournament_id}/register", response_model=TournamentRegistrationResult)
async def register_team_endpoint(
    tournament_id: str,
    payload: TournamentRegisterRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> TournamentRegistrationResult:
    """Register a team for a tournament (team captain only)."""
    return await register_team_for_tournament(
        db,
        tournament_id,
        payload.team_id,
        current_user["id"],
        redis=redis,
    )


@router.post("/{tournament_id}/start", response_model=BracketViewResponse)
async def start_tournament_endpoint(
    tournament_id: str,
    current_user: dict[str, Any] = Depends(require_organizer),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> BracketViewResponse:
    """Generate the bracket and start the tournament."""
    is_admin = current_user["role"] == UserRole.ADMIN.value
    return await start_tournament(
        db,
        tournament_id,
        current_user["id"],
        is_admin,
        redis=redis,
    )


@router.get("/{tournament_id}/bracket", response_model=BracketViewResponse)
async def get_bracket_endpoint(
    tournament_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> BracketViewResponse:
    """Get the tournament's bracket matches and standings."""
    return await get_tournament_bracket(db, tournament_id, redis=redis)
