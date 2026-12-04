"""Schemas for leaderboard, rating history, and scrim matchmaking."""

from datetime import datetime

from pydantic import BaseModel


class LeaderboardEntry(BaseModel):
    rank: int
    user_id: str
    name: str
    rating: int
    game_handles: dict[str, str]


class LeaderboardResponse(BaseModel):
    game: str | None = None
    items: list[LeaderboardEntry]
    total: int
    page: int
    limit: int


class RatingHistoryItem(BaseModel):
    id: str
    user_id: str
    match_id: str
    tournament_id: str
    old_rating: int
    new_rating: int
    delta: int
    created_at: datetime


class ScrimSuggestion(BaseModel):
    team_id: str
    name: str
    game: str
    rating: int
    rating_diff: int
