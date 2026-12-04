"""Match reporting, confirmation, dispute, and resolution routes."""

from typing import Any

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from core.database import get_database, get_redis
from core.deps import get_current_user, require_organizer
from models.common import UserRole
from schemas.match import (
    MatchDisputeRequest,
    MatchPublic,
    MatchReportRequest,
    MatchResolveRequest,
)
from services.ai_service import generate_match_recap, generate_tournament_summary
from services.match_service import (
    confirm_match_result,
    dispute_match_result,
    get_match,
    report_match_result,
    resolve_match_dispute,
)

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("/{match_id}", response_model=MatchPublic)
async def get_match_endpoint(
    match_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> MatchPublic:
    return await get_match(db, match_id)


@router.post("/{match_id}/report", response_model=MatchPublic)
async def report_match_endpoint(
    match_id: str,
    payload: MatchReportRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> MatchPublic:
    return await report_match_result(db, redis, match_id, current_user["id"], payload)


@router.post("/{match_id}/confirm", response_model=MatchPublic)
async def confirm_match_endpoint(
    match_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> MatchPublic:
    return await confirm_match_result(db, redis, match_id, current_user["id"])


@router.post("/{match_id}/dispute", response_model=MatchPublic)
async def dispute_match_endpoint(
    match_id: str,
    payload: MatchDisputeRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> MatchPublic:
    return await dispute_match_result(db, redis, match_id, current_user["id"], payload)


@router.post("/{match_id}/resolve", response_model=MatchPublic)
async def resolve_match_endpoint(
    match_id: str,
    payload: MatchResolveRequest,
    current_user: dict[str, Any] = Depends(require_organizer),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> MatchPublic:
    is_admin = current_user["role"] == UserRole.ADMIN.value
    return await resolve_match_dispute(
        db,
        redis,
        match_id,
        current_user["id"],
        is_admin,
        payload,
    )


@router.post("/{match_id}/recap")
async def generate_recap_endpoint(
    match_id: str,
    _user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> dict[str, str | None]:
    recap = await generate_match_recap(db, match_id)
    return {"match_id": match_id, "recap": recap}


@router.post("/tournaments/{tournament_id}/summary")
async def generate_summary_endpoint(
    tournament_id: str,
    _user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> dict[str, str | None]:
    summary = await generate_tournament_summary(db, tournament_id)
    return {"tournament_id": tournament_id, "summary": summary}
