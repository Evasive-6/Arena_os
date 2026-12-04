"""Rating persistence, leaderboard caching, history, and scrim matchmaking."""

import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from models.common import utc_now
from schemas.ratings import (
    LeaderboardEntry,
    LeaderboardResponse,
    RatingHistoryItem,
    ScrimSuggestion,
)
from services.ratings.elo import calculate_elo_update


async def apply_match_elo_updates(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    match_doc: dict[str, Any],
) -> None:
    """Update team and member Elo ratings after a confirmed match."""
    team_a_id = match_doc.get("team_a_id")
    team_b_id = match_doc.get("team_b_id")
    if not team_a_id or not team_b_id:
        return

    team_a = await db.teams.find_one({"id": team_a_id})
    team_b = await db.teams.find_one({"id": team_b_id})
    if team_a is None or team_b is None:
        return

    score_a = int(match_doc.get("score_a", 0))
    score_b = int(match_doc.get("score_b", 0))
    result = calculate_elo_update(
        int(team_a.get("rating", 1000)),
        int(team_b.get("rating", 1000)),
        score_a,
        score_b,
    )

    await db.teams.update_one({"id": team_a_id}, {"$set": {"rating": result.new_rating_a}})
    await db.teams.update_one({"id": team_b_id}, {"$set": {"rating": result.new_rating_b}})

    now = utc_now()
    for team_doc, delta in ((team_a, result.delta_a), (team_b, result.delta_b)):
        for member_id in team_doc.get("members", []):
            user_doc = await db.users.find_one({"id": member_id})
            if user_doc is None:
                continue
            old_r = int(user_doc.get("rating", 1000))
            new_r = max(100, old_r + delta)
            await db.users.update_one({"id": member_id}, {"$set": {"rating": new_r}})
            await db.rating_history.insert_one(
                {
                    "id": str(uuid.uuid4()),
                    "user_id": member_id,
                    "match_id": match_doc["id"],
                    "tournament_id": match_doc["tournament_id"],
                    "old_rating": old_r,
                    "new_rating": new_r,
                    "delta": new_r - old_r,
                    "created_at": now,
                }
            )

    if redis is not None:
        await redis.delete("cache:leaderboard:all")


async def get_leaderboard(
    db: AsyncIOMotorDatabase,
    redis: Redis | None = None,
    game: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> LeaderboardResponse:
    """Fetch paginated player leaderboard, optionally filtered by game handle."""
    normalized_game = game.lower().strip() if game else None
    cache_key = f"cache:leaderboard:{normalized_game or 'all'}:{page}:{limit}"
    if redis is not None and normalized_game is None and page == 1 and limit == 20:
        cached = await redis.get("cache:leaderboard:all")
        if cached:
            return LeaderboardResponse.model_validate(json.loads(cached))
    elif redis is not None:
        cached = await redis.get(cache_key)
        if cached:
            return LeaderboardResponse.model_validate(json.loads(cached))

    docs = await db.users.find({}).sort("rating", -1).to_list(length=500)
    if normalized_game:
        docs = [d for d in docs if normalized_game in d.get("game_handles", {})]

    total = len(docs)
    skip = (page - 1) * limit
    page_docs = docs[skip : skip + limit]
    entries = [
        LeaderboardEntry(
            rank=skip + idx + 1,
            user_id=d["id"],
            name=d["name"],
            rating=int(d.get("rating", 1000)),
            game_handles=d.get("game_handles", {}),
        )
        for idx, d in enumerate(page_docs)
    ]

    resp = LeaderboardResponse(
        game=normalized_game,
        items=entries,
        total=total,
        page=page,
        limit=limit,
    )
    if redis is not None:
        key_to_set = (
            "cache:leaderboard:all"
            if normalized_game is None and page == 1 and limit == 20
            else cache_key
        )
        await redis.set(key_to_set, resp.model_dump_json(), ex=30)
    return resp


async def get_user_rating_history(
    db: AsyncIOMotorDatabase,
    user_id: str,
) -> list[RatingHistoryItem]:
    """Return chronological rating history for a user."""
    docs = (
        await db.rating_history.find({"user_id": user_id})
        .sort("created_at", 1)
        .to_list(length=200)
    )
    return [RatingHistoryItem.model_validate(d) for d in docs]


async def find_scrim_opponents(
    db: AsyncIOMotorDatabase,
    team_id: str,
    rating_range: int = 200,
) -> list[ScrimSuggestion]:
    """Suggest scrim opponent teams in the same game within +-rating_range."""
    team = await db.teams.find_one({"id": team_id})
    if team is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")

    my_rating = int(team.get("rating", 1000))
    candidates = await db.teams.find({"game": team["game"]}).to_list(length=200)
    suggestions: list[ScrimSuggestion] = []
    for c in candidates:
        if c["id"] == team_id:
            continue
        diff = abs(int(c.get("rating", 1000)) - my_rating)
        if diff <= rating_range:
            suggestions.append(
                ScrimSuggestion(
                    team_id=c["id"],
                    name=c["name"],
                    game=c["game"],
                    rating=int(c.get("rating", 1000)),
                    rating_diff=diff,
                )
            )
    suggestions.sort(key=lambda s: s.rating_diff)
    return suggestions
