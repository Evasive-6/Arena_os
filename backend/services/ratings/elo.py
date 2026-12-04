"""Pure Elo rating calculation module."""

from dataclasses import dataclass


@dataclass(frozen=True)
class EloUpdateResult:
    new_rating_a: int
    new_rating_b: int
    delta_a: int
    delta_b: int


def expected_score(rating_a: int, rating_b: int) -> float:
    """Return expected win probability for player/team A against B."""
    return 1.0 / (1.0 + 10.0 ** ((rating_b - rating_a) / 400.0))


def calculate_elo_update(
    rating_a: int,
    rating_b: int,
    score_a: int,
    score_b: int,
    k_factor: int = 32,
) -> EloUpdateResult:
    """Compute updated Elo ratings after a match (supports win, loss, and draw)."""
    exp_a = expected_score(rating_a, rating_b)
    exp_b = 1.0 - exp_a

    if score_a > score_b:
        actual_a, actual_b = 1.0, 0.0
    elif score_b > score_a:
        actual_a, actual_b = 0.0, 1.0
    else:
        actual_a, actual_b = 0.5, 0.5

    delta_a = round(k_factor * (actual_a - exp_a))
    delta_b = round(k_factor * (actual_b - exp_b))

    return EloUpdateResult(
        new_rating_a=max(100, rating_a + delta_a),
        new_rating_b=max(100, rating_b + delta_b),
        delta_a=delta_a,
        delta_b=delta_b,
    )
