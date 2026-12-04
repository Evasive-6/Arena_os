"""Rule-based and statistical match result anomaly detection (no LLM)."""

from dataclasses import dataclass
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from services.audit_service import record_audit_log
from services.notification_service import create_notification


@dataclass(frozen=True)
class AnomalyResult:
    flagged: bool
    reason: str | None = None


def check_match_anomaly_rules(
    winner_rating: int,
    loser_rating: int,
    winner_score: int,
    loser_score: int,
    prior_upset_count: int = 0,
) -> AnomalyResult:
    """Detect statistical anomalies such as large rating-gap blowouts or repeated upsets."""
    rating_deficit = loser_rating - winner_rating
    margin = winner_score - loser_score

    if rating_deficit >= 250 and margin >= 8:
        return AnomalyResult(
            flagged=True,
            reason=(
                f"Statistical blowout upset: underdog (-{rating_deficit} Elo) "
                f"won by {margin} points ({winner_score}-{loser_score})."
            ),
        )

    if rating_deficit >= 200 and prior_upset_count >= 1:
        return AnomalyResult(
            flagged=True,
            reason=(
                f"Repeated upset anomaly: underdog (-{rating_deficit} Elo) "
                f"recorded {prior_upset_count + 1} major upsets."
            ),
        )

    return AnomalyResult(flagged=False)


async def evaluate_match_anomaly(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    match_doc: dict[str, Any],
) -> AnomalyResult:
    """Evaluate a completed match for statistical anomalies and alert the organizer."""
    winner_id = match_doc.get("winner_id")
    team_a_id = match_doc.get("team_a_id")
    team_b_id = match_doc.get("team_b_id")
    if not winner_id or not team_a_id or not team_b_id:
        return AnomalyResult(flagged=False)

    loser_id = team_b_id if winner_id == team_a_id else team_a_id
    winner_team = await db.teams.find_one({"id": winner_id})
    loser_team = await db.teams.find_one({"id": loser_id})
    if winner_team is None or loser_team is None:
        return AnomalyResult(flagged=False)

    score_a = int(match_doc.get("score_a", 0))
    score_b = int(match_doc.get("score_b", 0))
    w_score = score_a if winner_id == team_a_id else score_b
    l_score = score_b if winner_id == team_a_id else score_a

    prior_flags = await db.matches.count_documents(
        {
            "tournament_id": match_doc["tournament_id"],
            "winner_id": winner_id,
            "anomaly_flagged": True,
        }
    )

    result = check_match_anomaly_rules(
        winner_rating=int(winner_team.get("rating", 1000)),
        loser_rating=int(loser_team.get("rating", 1000)),
        winner_score=w_score,
        loser_score=l_score,
        prior_upset_count=prior_flags,
    )

    if result.flagged:
        await db.matches.update_one(
            {"id": match_doc["id"]},
            {"$set": {"anomaly_flagged": True, "anomaly_reason": result.reason}},
        )
        t_doc = await db.tournaments.find_one({"id": match_doc["tournament_id"]})
        if t_doc:
            await create_notification(
                db,
                redis,
                t_doc["organizer_id"],
                "anomaly_flagged",
                f"Match {match_doc['id']} flagged for review: {result.reason}",
                tournament_id=match_doc["tournament_id"],
            )
        await record_audit_log(
            db,
            actor_id="system:anomaly_detector",
            action="match_anomaly_flagged",
            entity="match",
            entity_id=match_doc["id"],
            before=None,
            after={"reason": result.reason},
        )

    return result
