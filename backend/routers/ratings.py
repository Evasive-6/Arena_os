"""Leaderboard, rating history, and scrim finder routes."""

from fastapi import APIRouter, Depends, Query
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from core.database import get_database, get_redis
from schemas.ratings import LeaderboardResponse, RatingHistoryItem, ScrimSuggestion
from services.rating_service import (
    find_scrim_opponents,
    get_leaderboard,
    get_user_rating_history,
)

router = APIRouter(tags=["ratings"])


@router.get("/leaderboard", response_model=LeaderboardResponse)
async def leaderboard_endpoint(
    game: str | None = None,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> LeaderboardResponse:
    """Get paginated player Elo leaderboard, optionally filtered by game."""
    return await get_leaderboard(db, redis=redis, game=game, page=page, limit=limit)


@router.get("/users/{user_id}/rating-history", response_model=list[RatingHistoryItem])
async def rating_history_endpoint(
    user_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[RatingHistoryItem]:
    """Get chronological rating history for a user."""
    return await get_user_rating_history(db, user_id)


@router.get("/scrims/suggestions", response_model=list[ScrimSuggestion])
async def scrim_suggestions_endpoint(
    team_id: str,
    rating_range: int = Query(default=200, ge=50, le=1000),
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[ScrimSuggestion]:
    """Suggest scrim opponents within a rating range."""
    return await find_scrim_opponents(db, team_id, rating_range=rating_range)
