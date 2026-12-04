"""Unit and integration tests for AI recaps (timeout/fallback) and anomaly flagging."""


from services.ai_service import generate_match_recap, generate_tournament_summary
from services.anomaly_service import check_match_anomaly_rules, evaluate_match_anomaly
from tests.fakes import FakeDatabase, FakeRedis


async def test_match_recap_uses_llm_and_falls_back_on_timeout() -> None:
    db = FakeDatabase()
    await db.teams.insert_one({"id": "ta", "name": "Sentinels", "rating": 1200})
    await db.teams.insert_one({"id": "tb", "name": "Cloud9", "rating": 1150})
    await db.matches.insert_one(
        {
            "id": "m1",
            "tournament_id": "t1",
            "round": 1,
            "team_a_id": "ta",
            "team_b_id": "tb",
            "score_a": 13,
            "score_b": 10,
            "status": "completed",
            "winner_id": "ta",
        }
    )

    async def fake_llm(_prompt: str) -> str:
        return "Sentinels edged out Cloud9 13-10 in a thrilling Round 1 clash."

    recap = await generate_match_recap(db, "m1", llm_caller=fake_llm)
    assert recap == "Sentinels edged out Cloud9 13-10 in a thrilling Round 1 clash."

    async def failing_llm(_prompt: str) -> str:
        raise TimeoutError("LLM timed out")

    fallback = await generate_match_recap(db, "m1", llm_caller=failing_llm)
    assert fallback is not None
    assert "Sentinels defeated Cloud9" in fallback


async def test_tournament_summary_fallback() -> None:
    db = FakeDatabase()
    await db.teams.insert_one({"id": "ta", "name": "FNATIC", "rating": 1400})
    await db.tournaments.insert_one(
        {"id": "t1", "title": "Masters", "game": "valorant"}
    )
    await db.matches.insert_one(
        {
            "id": "m1",
            "tournament_id": "t1",
            "round": 2,
            "status": "completed",
            "winner_id": "ta",
            "is_bye": False,
        }
    )

    summary = await generate_tournament_summary(db, "t1")
    assert summary is not None
    assert "FNATIC" in summary


async def test_statistical_anomaly_flagging_and_organizer_alert() -> None:
    res = check_match_anomaly_rules(
        winner_rating=900,
        loser_rating=1300,
        winner_score=13,
        loser_score=2,
    )
    assert res.flagged is True
    assert res.reason is not None

    db = FakeDatabase()
    redis = FakeRedis()
    await db.tournaments.insert_one(
        {"id": "t1", "organizer_id": "org-1", "game": "valorant"}
    )
    await db.teams.insert_one({"id": "ta", "name": "Underdog", "rating": 900})
    await db.teams.insert_one({"id": "tb", "name": "Favorite", "rating": 1350})
    await db.matches.insert_one(
        {
            "id": "m-anom",
            "tournament_id": "t1",
            "team_a_id": "ta",
            "team_b_id": "tb",
            "score_a": 13,
            "score_b": 1,
            "winner_id": "ta",
        }
    )

    out = await evaluate_match_anomaly(
        db,
        redis,
        await db.matches.find_one({"id": "m-anom"}),
    )
    assert out.flagged is True
    assert await db.notifications.count_documents({"user_id": "org-1"}) == 1
    assert await db.audit_logs.count_documents({"action": "match_anomaly_flagged"}) == 1
