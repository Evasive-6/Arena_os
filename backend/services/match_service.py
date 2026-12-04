"""Match result reporting, optimistic concurrency, disputes, and bracket progression."""

from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from models.common import MatchStatus, TournamentStatus, utc_now
from schemas.match import (
    MatchDisputeRequest,
    MatchPublic,
    MatchReportRequest,
    MatchResolveRequest,
)
from services.ai_service import schedule_background_recap
from services.anomaly_service import evaluate_match_anomaly
from services.audit_service import record_audit_log
from services.bracket import BracketMatch, advance_match_result
from services.notification_service import create_notification
from services.rating_service import apply_match_elo_updates
from services.realtime import publish_tournament_event


async def get_match(db: AsyncIOMotorDatabase, match_id: str) -> MatchPublic:
    doc = await db.matches.find_one({"id": match_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")
    return MatchPublic.model_validate(doc)


async def _get_match_captains(
    db: AsyncIOMotorDatabase,
    match_doc: dict[str, Any],
) -> tuple[str | None, str | None]:
    team_a = (
        await db.teams.find_one({"id": match_doc["team_a_id"]})
        if match_doc.get("team_a_id")
        else None
    )
    team_b = (
        await db.teams.find_one({"id": match_doc["team_b_id"]})
        if match_doc.get("team_b_id")
        else None
    )
    cap_a = team_a["captain_id"] if team_a else None
    cap_b = team_b["captain_id"] if team_b else None
    return cap_a, cap_b


async def _finalize_and_advance(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    match_doc: dict[str, Any],
    score_a: int,
    score_b: int,
    winner_id: str | None,
) -> None:
    """Persist bracket advancement, update Elo ratings, and check tournament completion."""
    tid = match_doc["tournament_id"]
    all_docs = await db.matches.find({"tournament_id": tid}).to_list(length=500)
    bracket_matches = [BracketMatch.model_validate(d) for d in all_docs]

    advance_match_result(bracket_matches, match_doc["id"], score_a, score_b, winner_id=winner_id)

    now = utc_now()
    for bm in bracket_matches:
        await db.matches.update_one(
            {"id": bm.id},
            {
                "$set": {
                    "team_a_id": bm.team_a_id,
                    "team_b_id": bm.team_b_id,
                    "score_a": bm.score_a,
                    "score_b": bm.score_b,
                    "status": bm.status.value,
                    "winner_id": bm.winner_id,
                    "is_bye": bm.is_bye,
                    "version": bm.version,
                    "updated_at": now,
                }
            },
        )

    updated_match = await db.matches.find_one({"id": match_doc["id"]})
    if updated_match:
        await evaluate_match_anomaly(db, redis, updated_match)
        await apply_match_elo_updates(db, redis, updated_match)
        schedule_background_recap(db, match_doc["id"])

    if redis is not None:
        await redis.delete(f"cache:bracket:{tid}")
        await redis.delete(f"cache:tournament:{tid}")

    await publish_tournament_event(
        redis,
        tid,
        "bracket_updated",
        {"tournament_id": tid, "match_id": match_doc["id"]},
    )

    # Check if all non-bye/all matches in tournament are completed
    if all(bm.status == MatchStatus.COMPLETED for bm in bracket_matches):
        await db.tournaments.update_one(
            {"id": tid},
            {"$set": {"status": TournamentStatus.COMPLETED.value}},
        )
        await publish_tournament_event(
            redis,
            tid,
            "tournament_status_changed",
            {"tournament_id": tid, "status": TournamentStatus.COMPLETED.value},
        )


async def report_match_result(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    match_id: str,
    actor_id: str,
    payload: MatchReportRequest,
) -> MatchPublic:
    """Report a match score using optimistic concurrency on the version field."""
    doc = await db.matches.find_one({"id": match_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")
    if doc["status"] not in (MatchStatus.READY.value, MatchStatus.IN_PROGRESS.value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Match is not accepting score reports in its current status.",
        )

    cap_a, cap_b = await _get_match_captains(db, doc)
    if actor_id not in (cap_a, cap_b):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only participating team captains can report match scores.",
        )

    now = utc_now()
    res = await db.matches.update_one(
        {"id": match_id, "version": payload.expected_version},
        {
            "$set": {
                "score_a": payload.score_a,
                "score_b": payload.score_b,
                "status": MatchStatus.AWAITING_CONFIRMATION.value,
                "reported_by": actor_id,
                "updated_at": now,
            },
            "$inc": {"version": 1},
        },
    )
    if res.matched_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Match was modified concurrently. Refresh and retry.",
        )

    opposing_cap = cap_b if actor_id == cap_a else cap_a
    if opposing_cap:
        await create_notification(
            db,
            redis,
            opposing_cap,
            "match_confirmation_needed",
            (
                f"Opponent reported score {payload.score_a}-{payload.score_b}. "
                "Please confirm or dispute."
            ),
            tournament_id=doc["tournament_id"],
        )

    await publish_tournament_event(
        redis,
        doc["tournament_id"],
        "match_updated",
        {"match_id": match_id, "status": MatchStatus.AWAITING_CONFIRMATION.value},
    )
    return await get_match(db, match_id)


async def confirm_match_result(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    match_id: str,
    actor_id: str,
) -> MatchPublic:
    """Confirm a reported match score (opposing captain only)."""
    doc = await db.matches.find_one({"id": match_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")
    if doc["status"] != MatchStatus.AWAITING_CONFIRMATION.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Match is not awaiting confirmation.",
        )

    cap_a, cap_b = await _get_match_captains(db, doc)
    if actor_id not in (cap_a, cap_b):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only participating team captains can confirm match scores.",
        )
    if doc.get("reported_by") == actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The opposing captain must confirm the reported score.",
        )

    await db.matches.update_one(
        {"id": match_id},
        {"$set": {"confirmed_by": actor_id, "updated_at": utc_now()}},
    )
    await _finalize_and_advance(
        db,
        redis,
        doc,
        int(doc["score_a"]),
        int(doc["score_b"]),
        winner_id=None,
    )
    await publish_tournament_event(
        redis,
        doc["tournament_id"],
        "match_updated",
        {"match_id": match_id, "status": MatchStatus.COMPLETED.value},
    )
    return await get_match(db, match_id)


async def dispute_match_result(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    match_id: str,
    actor_id: str,
    payload: MatchDisputeRequest,
) -> MatchPublic:
    """Dispute a reported match score (opposing captain only)."""
    doc = await db.matches.find_one({"id": match_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")
    if doc["status"] != MatchStatus.AWAITING_CONFIRMATION.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only matches awaiting confirmation can be disputed.",
        )

    cap_a, cap_b = await _get_match_captains(db, doc)
    if actor_id not in (cap_a, cap_b) or doc.get("reported_by") == actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the opposing captain can dispute this result.",
        )

    await db.matches.update_one(
        {"id": match_id},
        {
            "$set": {"status": MatchStatus.DISPUTED.value, "updated_at": utc_now()},
            "$inc": {"version": 1},
        },
    )

    await record_audit_log(
        db,
        actor_id=actor_id,
        action="match_disputed",
        entity="match",
        entity_id=match_id,
        before={"status": doc["status"], "score_a": doc["score_a"], "score_b": doc["score_b"]},
        after={"status": MatchStatus.DISPUTED.value, "reason": payload.reason},
    )

    t_doc = await db.tournaments.find_one({"id": doc["tournament_id"]})
    if t_doc:
        await create_notification(
            db,
            redis,
            t_doc["organizer_id"],
            "dispute_opened",
            f"Dispute opened on match {match_id}: {payload.reason}",
            tournament_id=doc["tournament_id"],
        )

    await publish_tournament_event(
        redis,
        doc["tournament_id"],
        "match_updated",
        {"match_id": match_id, "status": MatchStatus.DISPUTED.value},
    )
    return await get_match(db, match_id)


async def resolve_match_dispute(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    match_id: str,
    actor_id: str,
    is_admin: bool,
    payload: MatchResolveRequest,
) -> MatchPublic:
    """Organizer or admin resolves a disputed match and records an audit log."""
    doc = await db.matches.find_one({"id": match_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found.")

    t_doc = await db.tournaments.find_one({"id": doc["tournament_id"]})
    if t_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found.")
    if not is_admin and t_doc["organizer_id"] != actor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the tournament organizer can resolve match disputes.",
        )

    before_state = {
        "status": doc["status"],
        "score_a": doc["score_a"],
        "score_b": doc["score_b"],
        "winner_id": doc.get("winner_id"),
    }
    await db.matches.update_one(
        {"id": match_id},
        {"$set": {"confirmed_by": actor_id, "updated_at": utc_now()}},
    )
    await _finalize_and_advance(
        db,
        redis,
        doc,
        payload.score_a,
        payload.score_b,
        winner_id=payload.winner_id,
    )

    updated = await get_match(db, match_id)
    await record_audit_log(
        db,
        actor_id=actor_id,
        action="match_resolved",
        entity="match",
        entity_id=match_id,
        before=before_state,
        after={
            "status": updated.status.value,
            "score_a": updated.score_a,
            "score_b": updated.score_b,
            "winner_id": updated.winner_id,
            "reason": payload.reason,
        },
    )
    return updated
