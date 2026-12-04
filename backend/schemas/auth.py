"""Authentication and user profile schemas."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from models.common import UserRole


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = Field(default=UserRole.PLAYER)
    game_handles: dict[str, str] = Field(default_factory=dict)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserPublic(BaseModel):
    id: str
    name: str
    email: EmailStr
    role: UserRole
    game_handles: dict[str, str] = Field(default_factory=dict)
    rating: int = 1000
    created_at: datetime


class UserUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    game_handles: dict[str, str] | None = None
