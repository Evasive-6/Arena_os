"""AI match recap and tournament summary generation with timeout and graceful fallback."""

import asyncio
from collections.abc import Awaitable, Callable

import httpx
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.config import get_settings
from core.logging import get_logger

logger = get_logger("arenaos.ai")

LLMCaller = Callable[[str], Awaitable[str]]


async def _default_llm_call(prompt: str) -> str:
    """Call OpenAI-compatible chat completions API; raises if unconfigured."""
    settings = get_settings()
    if not settings.llm_api_key or settings.llm_api_key.startswith("replace-"):
        raise RuntimeError("LLM API key not configured")

    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.llm_api_key}"},
            json={
                "model": settings.llm_model,
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an esports broadcast analyst writing concise recaps.",
                    },
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": 180,
                "temperature": 0.6,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"]).strip()


def _fallback_match_recap(
    team_a_name: str,
    team_b_name: str,
    score_a: int,
    score_b: int,
    round_num: int,
) -> str:
    winner = team_a_name if score_a >= score_b else team_b_name
    loser = team_b_name if score_a >= score_b else team_a_name
    hi, lo = max(score_a, score_b), min(score_a, score_b)
    return (
        f"In Round {round_num}, {winner} defeated {loser} with a final score of {hi}-{lo} "
        "to advance in the bracket."
    )


async def generate_match_recap(
    db: AsyncIOMotorDatabase,
    match_id: str,
    llm_caller: LLMCaller | None = None,
) -> str | None:
    """Generate and persist a match recap with timeout and graceful fallback."""
    match_doc = await db.matches.find_one({"id": match_id})
    if match_doc is None:
        return None

    team_a = (
        await db.teams.find_one({"id": match_doc.get("team_a_id")})
        if match_doc.get("team_a_id")
        else None
    )
    team_b = (
        await db.teams.find_one({"id": match_doc.get("team_b_id")})
        if match_doc.get("team_b_id")
        else None
    )
    name_a = team_a["name"] if team_a else "Team A"
    name_b = team_b["name"] if team_b else "Team B"
    score_a = int(match_doc.get("score_a", 0))
    score_b = int(match_doc.get("score_b", 0))
    round_num = int(match_doc.get("round", 1))

    prompt = (
        f"Write a 2-sentence esports match recap for Round {round_num}: "
        f"{name_a} ({score_a}) vs {name_b} ({score_b})."
    )
    caller = llm_caller or _default_llm_call
    timeout = get_settings().llm_timeout_seconds

    try:
        recap = await asyncio.wait_for(caller(prompt), timeout=timeout)
    except Exception as exc:
        logger.warning("LLM match recap failed/timed out, using fallback: %s", exc)
        recap = _fallback_match_recap(name_a, name_b, score_a, score_b, round_num)

    await db.matches.update_one({"id": match_id}, {"$set": {"recap": recap}})
    return recap


async def generate_tournament_summary(
    db: AsyncIOMotorDatabase,
    tournament_id: str,
    llm_caller: LLMCaller | None = None,
) -> str | None:
    """Generate and persist a tournament completion summary."""
    t_doc = await db.tournaments.find_one({"id": tournament_id})
    if t_doc is None:
        return None

    matches = await db.matches.find({"tournament_id": tournament_id}).to_list(length=500)
    completed = [m for m in matches if m.get("status") == "completed" and not m.get("is_bye")]
    final_match = max(completed, key=lambda m: int(m.get("round", 0)), default=None)
    champion_id = final_match.get("winner_id") if final_match else None
    champ_team = await db.teams.find_one({"id": champion_id}) if champion_id else None
    champ_name = champ_team["name"] if champ_team else "TBD"
    upset_count = sum(1 for m in completed if m.get("anomaly_flagged"))

    prompt = (
        f"Summarize the {t_doc['game']} tournament '{t_doc['title']}'. "
        f"Champion: {champ_name}. Completed matches: {len(completed)}. "
        f"Flagged upsets: {upset_count}."
    )
    caller = llm_caller or _default_llm_call
    timeout = get_settings().llm_timeout_seconds

    try:
        summary = await asyncio.wait_for(caller(prompt), timeout=timeout)
    except Exception as exc:
        logger.warning("LLM tournament summary failed/timed out, using fallback: %s", exc)
        summary = (
            f"{t_doc['title']} ({t_doc['game']}) concluded with {champ_name} crowned champion "
            f"across {len(completed)} played matches ({upset_count} flagged upsets)."
        )

    await db.tournaments.update_one({"id": tournament_id}, {"$set": {"summary": summary}})
    return summary


def schedule_background_recap(db: AsyncIOMotorDatabase, match_id: str) -> None:
    """Fire-and-forget background task so LLM latency never blocks match confirmation."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(generate_match_recap(db, match_id))
    except RuntimeError:
        pass
