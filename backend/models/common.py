"""Shared domain enums, constants, and time helpers."""

from datetime import UTC, datetime
from enum import StrEnum


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class UserRole(StrEnum):
    PLAYER = "player"
    ORGANIZER = "organizer"
    ADMIN = "admin"


class InviteStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class TournamentFormat(StrEnum):
    SINGLE_ELIM = "single_elim"
    DOUBLE_ELIM = "double_elim"
    ROUND_ROBIN = "round_robin"


class TournamentStatus(StrEnum):
    DRAFT = "draft"
    REGISTRATION_OPEN = "registration_open"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class MatchStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    IN_PROGRESS = "in_progress"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    DISPUTED = "disputed"
    COMPLETED = "completed"


class PaymentStatus(StrEnum):
    CREATED = "created"
    PAID = "paid"
    FAILED = "failed"
    REFUNDED = "refunded"


DEFAULT_SUPPORTED_GAMES: tuple[str, ...] = (
    "valorant",
    "free_fire",
    "bgmi",
    "minecraft",
)
