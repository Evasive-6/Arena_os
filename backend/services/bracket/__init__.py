"""Bracket engine public exports."""

from services.bracket.generator import (
    advance_match_result,
    compute_round_robin_standings,
    generate_bracket,
    generate_double_elimination,
    generate_round_robin,
    generate_single_elimination,
    withdraw_team,
)
from services.bracket.types import (
    BracketGenerationRequest,
    BracketGenerationResponse,
    BracketMatch,
    RoundRobinStanding,
    SeededTeam,
)

__all__ = [
    "BracketGenerationRequest",
    "BracketGenerationResponse",
    "BracketMatch",
    "RoundRobinStanding",
    "SeededTeam",
    "advance_match_result",
    "compute_round_robin_standings",
    "generate_bracket",
    "generate_double_elimination",
    "generate_round_robin",
    "generate_single_elimination",
    "withdraw_team",
]
