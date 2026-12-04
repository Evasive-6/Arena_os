"""Tournament schemas for creation, filtering, registration, and bracket views."""

from datetime import datetime

from pydantic import BaseModel, Field

from models.common import TournamentFormat, TournamentStatus
from services.bracket.types import BracketMatch, RoundRobinStanding


class TournamentCreateRequest(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    game: str = Field(min_length=2, max_length=40)
    format: TournamentFormat = TournamentFormat.SINGLE_ELIM
    max_teams: int = Field(ge=2, le=64)
    team_size: int = Field(ge=1, le=10)
    entry_fee: int = Field(default=0, ge=0)  # in paise
    prize_pool: int = Field(default=0, ge=0)
    rules: str = Field(default="", max_length=5000)
    registration_deadline: datetime | None = None
    start_time: datetime | None = None


class TournamentUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    rules: str | None = Field(default=None, max_length=5000)
    status: TournamentStatus | None = None
    max_teams: int | None = Field(default=None, ge=2, le=64)
    registration_deadline: datetime | None = None
    start_time: datetime | None = None


class TournamentRegisterRequest(BaseModel):
    team_id: str


class TournamentRegistrationResult(BaseModel):
    tournament_id: str
    team_id: str
    registered: bool
    payment_required: bool = False
    entry_fee: int = 0
    message: str


class TournamentPublic(BaseModel):
    id: str
    title: str
    game: str
    organizer_id: str
    format: TournamentFormat
    max_teams: int
    team_size: int
    entry_fee: int
    prize_pool: int
    rules: str
    status: TournamentStatus
    registration_deadline: datetime | None = None
    start_time: datetime | None = None
    registered_teams: list[str]
    created_at: datetime


class TournamentListResponse(BaseModel):
    items: list[TournamentPublic]
    total: int
    page: int
    limit: int


class BracketViewResponse(BaseModel):
    tournament: TournamentPublic
    matches: list[BracketMatch]
    standings: list[RoundRobinStanding] = Field(default_factory=list)
