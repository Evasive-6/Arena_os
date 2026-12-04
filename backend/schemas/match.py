"""Match reporting, confirmation, dispute, and resolution schemas."""

from datetime import datetime

from pydantic import BaseModel, Field

from models.common import MatchStatus


class MatchReportRequest(BaseModel):
    score_a: int = Field(ge=0)
    score_b: int = Field(ge=0)
    expected_version: int = Field(ge=1)


class MatchDisputeRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class MatchResolveRequest(BaseModel):
    score_a: int = Field(ge=0)
    score_b: int = Field(ge=0)
    winner_id: str | None = None
    reason: str = Field(default="Organizer resolution", max_length=500)


class MatchPublic(BaseModel):
    id: str
    tournament_id: str
    round: int
    position: int
    bracket_section: str = "winners"
    team_a_id: str | None = None
    team_b_id: str | None = None
    score_a: int = 0
    score_b: int = 0
    status: MatchStatus
    reported_by: str | None = None
    confirmed_by: str | None = None
    winner_id: str | None = None
    next_match_id: str | None = None
    loser_next_match_id: str | None = None
    recap: str | None = None
    version: int = 1
    updated_at: datetime
