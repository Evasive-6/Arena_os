"""Team management request and response schemas."""

from datetime import datetime

from pydantic import BaseModel, Field

from models.common import InviteStatus


class TeamInviteItem(BaseModel):
    user_id: str
    status: InviteStatus


class TeamCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    game: str = Field(min_length=2, max_length=40)


class TeamUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=60)


class TeamInviteRequest(BaseModel):
    email_or_name: str = Field(min_length=2, max_length=120)


class TeamPublic(BaseModel):
    id: str
    name: str
    game: str
    captain_id: str
    members: list[str]
    invites: list[TeamInviteItem]
    rating: int = 1000
    created_at: datetime
