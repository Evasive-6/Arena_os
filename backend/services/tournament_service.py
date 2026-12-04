"""Tournament lifecycle, registration, caching, and bracket orchestration."""

import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from models.common import TournamentFormat, TournamentStatus, utc_now
from schemas.tournament import (
    BracketViewResponse,
    TournamentCreateRequest,
    TournamentListResponse,
    TournamentPublic,
    TournamentRegistrationResult,
    TournamentUpdateRequest,
)
from services.bracket import (
    BracketMatch,
    SeededTeam,
    compute_round_robin_standings,
    generate_bracket,
)


def _to_tournament_public(doc: dict[str, Any]) -> TournamentPublic:
    return TournamentPublic(
        id=doc["id"],
        title=doc["title"],
        game=doc["game"],
        organizer_id=doc["organizer_id"],
        format=TournamentFormat(doc["format"]),
        max_teams=int(doc["max_teams"]),
        team_size=int(doc["team_size"]),
        entry_fee=int(doc.get("entry_fee", 0)),
        prize_pool=int(doc.get("prize_pool", 0)),
        rules=doc.get("rules", ""),
        status=TournamentStatus(doc["status"]),
        registration_deadline=doc.get("registration_deadline"),
        start_time=doc.get("start_time"),
        registered_teams=list(doc.get("registered_teams", [])),
        created_at=doc["created_at"],
    )


async def _invalidate_tournament_cache(redis: Redis | None, tournament_id: str) -> None:
    if redis is None:
        return
    await redis.delete(f"cache:tournament:{tournament_id}")
    await redis.delete(f"cache:bracket:{tournament_id}")


async def create_tournament(
    db: AsyncIOMotorDatabase,
    organizer_id: str,
    payload: TournamentCreateRequest,
) -> TournamentPublic:
    """Create a tournament in draft status."""
    doc = {
        "id": str(uuid.uuid4()),
        "title": payload.title.strip(),
        "game": payload.game.lower().strip(),
        "organizer_id": organizer_id,
        "format": payload.format.value,
        "max_teams": payload.max_teams,
        "team_size": payload.team_size,
        "entry_fee": payload.entry_fee,
        "prize_pool": payload.prize_pool,
        "rules": payload.rules,
        "status": TournamentStatus.DRAFT.value,
        "registration_deadline": payload.registration_deadline,
        "start_time": payload.start_time,
        "registered_teams": [],
        "created_at": utc_now(),
    }
    await db.tournaments.insert_one(doc)
    return _to_tournament_public(doc)


async def list_tournaments(
    db: AsyncIOMotorDatabase,
    game: str | None = None,
    tournament_status: TournamentStatus | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = 1,
    limit: int = 20,
) -> TournamentListResponse:
    """List tournaments with optional filters and pagination."""
    query: dict[str, Any] = {}
    if game:
        query["game"] = game.lower().strip()
    if tournament_status:
        query["status"] = tournament_status.value
    if date_from or date_to:
        date_filter: dict[str, Any] = {}
        if date_from:
            date_filter["$gte"] = date_from
        if date_to:
            date_filter["$lte"] = date_to
        query["start_time"] = date_filter

    total = await db.tournaments.count_documents(query)
    skip = (page - 1) * limit
    docs = (
        await db.tournaments.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
        .to_list(length=limit)
    )
    return TournamentListResponse(
        items=[_to_tournament_public(d) for d in docs],
        total=total,
        page=page,
        limit=limit,
    )


async def get_tournament(
    db: AsyncIOMotorDatabase,
    tournament_id: str,
    redis: Redis | None = None,
) -> TournamentPublic:
    """Fetch a tournament by ID, using Redis cache when available."""
    cache_key = f"cache:tournament:{tournament_id}"
    if redis is not None:
        cached = await redis.get(cache_key)
        if cached:
            return TournamentPublic.model_validate_json(cached)

    doc = await db.tournaments.find_one({"id": tournament_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found.")

    result = _to_tournament_public(doc)
    if redis is not None:
        await redis.set(cache_key, result.model_dump_json(), ex=60)
    return result


async def update_tournament(
    db: AsyncIOMotorDatabase,
    tournament_id: str,
    actor_id: str,
    is_admin: bool,
    payload: TournamentUpdateRequest,
    redis: Redis | None = None,
) -> TournamentPublic:
    """Update tournament settings or transition status (organizer owner or admin)."""
    doc = await db.tournaments.find_one({"id": tournament_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found.")
    if not is_admin and doc["organizer_id"] != actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the tournament organizer can update this tournament.",
        )

    updates: dict[str, Any] = {}
    if payload.title is not None:
        updates["title"] = payload.title.strip()
    if payload.rules is not None:
        updates["rules"] = payload.rules
    if payload.max_teams is not None:
        updates["max_teams"] = payload.max_teams
    if payload.registration_deadline is not None:
        updates["registration_deadline"] = payload.registration_deadline
    if payload.start_time is not None:
        updates["start_time"] = payload.start_time
    if payload.status is not None:
        updates["status"] = payload.status.value

    if updates:
        await db.tournaments.update_one({"id": tournament_id}, {"$set": updates})
        await _invalidate_tournament_cache(redis, tournament_id)

    return await get_tournament(db, tournament_id, redis=redis)


async def register_team_for_tournament(
    db: AsyncIOMotorDatabase,
    tournament_id: str,
    team_id: str,
    actor_id: str,
    redis: Redis | None = None,
) -> TournamentRegistrationResult:
    """Register a team for an open tournament (captain only)."""
    t_doc = await db.tournaments.find_one({"id": tournament_id})
    if t_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found.")
    if t_doc["status"] != TournamentStatus.REGISTRATION_OPEN.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tournament registration is not open.",
        )

    team_doc = await db.teams.find_one({"id": team_id})
    if team_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")
    if team_doc["captain_id"] != actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the team captain can register the team.",
        )
    if team_doc["game"] != t_doc["game"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Team game does not match tournament game.",
        )
    if len(team_doc.get("members", [])) != int(t_doc["team_size"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Team size must be {t_doc['team_size']} to register.",
        )

    registered = list(t_doc.get("registered_teams", []))
    if team_id in registered:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Team is already registered for this tournament.",
        )
    if len(registered) >= int(t_doc["max_teams"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tournament has reached maximum team capacity.",
        )

    entry_fee = int(t_doc.get("entry_fee", 0))
    if entry_fee > 0:
        return TournamentRegistrationResult(
            tournament_id=tournament_id,
            team_id=team_id,
            registered=False,
            payment_required=True,
            entry_fee=entry_fee,
            message="Entry fee payment required to complete registration.",
        )

    await db.tournaments.update_one(
        {"id": tournament_id},
        {"$push": {"registered_teams": team_id}},
    )
    await _invalidate_tournament_cache(redis, tournament_id)
    return TournamentRegistrationResult(
        tournament_id=tournament_id,
        team_id=team_id,
        registered=True,
        payment_required=False,
        entry_fee=0,
        message="Team registered successfully.",
    )


async def start_tournament(
    db: AsyncIOMotorDatabase,
    tournament_id: str,
    actor_id: str,
    is_admin: bool,
    redis: Redis | None = None,
) -> BracketViewResponse:
    """Close registration, generate the bracket, persist matches, and start tournament."""
    t_doc = await db.tournaments.find_one({"id": tournament_id})
    if t_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found.")
    if not is_admin and t_doc["organizer_id"] != actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the tournament organizer can start this tournament.",
        )
    if t_doc["status"] not in (
        TournamentStatus.DRAFT.value,
        TournamentStatus.REGISTRATION_OPEN.value,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tournament cannot be started from its current status.",
        )

    team_ids = list(t_doc.get("registered_teams", []))
    if len(team_ids) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 2 registered teams are required to start a tournament.",
        )

    team_docs = await db.teams.find({"id": {"$in": team_ids}}).to_list(length=len(team_ids))
    seeded = [
        SeededTeam(
            team_id=td["id"],
            name=td["name"],
            rating=int(td.get("rating", 1000)),
        )
        for td in team_docs
    ]

    fmt = TournamentFormat(t_doc["format"])
    bracket = generate_bracket(tournament_id, fmt, seeded)

    now = utc_now()
    match_docs = []
    for m in bracket.matches:
        d = m.model_dump()
        d["status"] = m.status.value
        d["reported_by"] = None
        d["confirmed_by"] = None
        d["recap"] = None
        d["updated_at"] = now
        match_docs.append(d)

    if match_docs:
        await db.matches.insert_many(match_docs)

    await db.tournaments.update_one(
        {"id": tournament_id},
        {"$set": {"status": TournamentStatus.IN_PROGRESS.value}},
    )
    await _invalidate_tournament_cache(redis, tournament_id)
    return await get_tournament_bracket(db, tournament_id, redis=redis)


async def get_tournament_bracket(
    db: AsyncIOMotorDatabase,
    tournament_id: str,
    redis: Redis | None = None,
) -> BracketViewResponse:
    """Return tournament metadata, bracket matches, and standings (for round robin)."""
    cache_key = f"cache:bracket:{tournament_id}"
    if redis is not None:
        cached = await redis.get(cache_key)
        if cached:
            return BracketViewResponse.model_validate(json.loads(cached))

    tournament = await get_tournament(db, tournament_id, redis=redis)
    match_docs = (
        await db.matches.find({"tournament_id": tournament_id})
        .sort("round", 1)
        .to_list(length=500)
    )
    matches = [BracketMatch.model_validate(m) for m in match_docs]

    standings = []
    if tournament.format == TournamentFormat.ROUND_ROBIN and tournament.registered_teams:
        team_docs = await db.teams.find(
            {"id": {"$in": tournament.registered_teams}}
        ).to_list(length=len(tournament.registered_teams))
        seeded = [
            SeededTeam(team_id=td["id"], name=td["name"], rating=int(td.get("rating", 1000)))
            for td in team_docs
        ]
        standings = compute_round_robin_standings(matches, seeded)

    view = BracketViewResponse(tournament=tournament, matches=matches, standings=standings)
    if redis is not None:
        await redis.set(cache_key, view.model_dump_json(), ex=30)
    return view
