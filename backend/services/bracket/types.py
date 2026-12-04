"""Pure data structures for ArenaOS bracket generation and advancement."""

from pydantic import BaseModel, Field

from models.common import MatchStatus, TournamentFormat


class SeededTeam(BaseModel):
    team_id: str
    name: str = ""
    rating: int = 1000


class BracketMatch(BaseModel):
    id: str
    tournament_id: str
    round: int
    position: int
    bracket_section: str = (
        "winners"  # winners | losers | grand_final | grand_final_reset | round_robin
    )
    team_a_id: str | None = None
    team_b_id: str | None = None
    score_a: int = 0
    score_b: int = 0
    status: MatchStatus = MatchStatus.PENDING
    winner_id: str | None = None
    next_match_id: str | None = None
    next_match_slot: str | None = None  # "a" | "b"
    loser_next_match_id: str | None = None
    loser_next_match_slot: str | None = None  # "a" | "b"
    is_bye: bool = False
    version: int = 1


class BracketGenerationRequest(BaseModel):
    tournament_id: str
    format: TournamentFormat
    teams: list[SeededTeam] = Field(min_length=2, max_length=64)


class BracketGenerationResponse(BaseModel):
    tournament_id: str
    format: TournamentFormat
    total_rounds: int
    matches: list[BracketMatch]


class RoundRobinStanding(BaseModel):
    team_id: str
    played: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    points: int = 0
    score_for: int = 0
    score_against: int = 0
    score_diff: int = 0
