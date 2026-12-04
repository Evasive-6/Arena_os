"""Unit and API tests for Elo ratings, leaderboard, history, and scrim finder."""

from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from core.database import get_database, get_redis
from main import create_app
from services.rating_service import apply_match_elo_updates
from services.ratings import calculate_elo_update
from tests.fakes import FakeDatabase, FakeRedis


def test_elo_calculation_upset_vs_expected_win() -> None:
    # Underdog (1000) beats favorite (1400) -> large positive delta
    upset = calculate_elo_update(1000, 1400, 13, 5)
    assert upset.delta_a > 25
    assert upset.delta_b == -upset.delta_a

    # Draw between equal ratings -> 0 change
    draw = calculate_elo_update(1200, 1200, 10, 10)
    assert draw.delta_a == 0
    assert draw.delta_b == 0


@pytest_asyncio.fixture
async def ratings_client() -> AsyncIterator[tuple[AsyncClient, FakeDatabase, FakeRedis]]:
    db = FakeDatabase()
    redis = FakeRedis()
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis] = lambda: redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, db, redis


async def test_leaderboard_history_and_scrims(
    ratings_client: tuple[AsyncClient, FakeDatabase, FakeRedis],
) -> None:
    client, db, redis = ratings_client

    r1 = await client.post(
        "/auth/register",
        json={
            "name": "Aspas",
            "email": "aspas@arenaos.gg",
            "password": "Password123!",
            "game_handles": {"valorant": "aspas#BR"},
        },
    )
    r2 = await client.post(
        "/auth/register",
        json={
            "name": "Yay",
            "email": "yay@arenaos.gg",
            "password": "Password123!",
            "game_handles": {"valorant": "yay#NA"},
        },
    )
    t1 = r1.json()["access_token"]
    t2 = r2.json()["access_token"]

    team_a = (
        await client.post(
            "/teams",
            headers={"Authorization": f"Bearer {t1}"},
            json={"name": "LOUD", "game": "valorant"},
        )
    ).json()
    team_b = (
        await client.post(
            "/teams",
            headers={"Authorization": f"Bearer {t2}"},
            json={"name": "OpTic", "game": "valorant"},
        )
    ).json()

    await apply_match_elo_updates(
        db,
        redis,
        {
            "id": "m-1",
            "tournament_id": "t-1",
            "team_a_id": team_a["id"],
            "team_b_id": team_b["id"],
            "score_a": 13,
            "score_b": 9,
        },
    )

    lb = await client.get("/leaderboard?game=valorant")
    assert lb.status_code == 200
    items = lb.json()["items"]
    assert len(items) == 2
    assert items[0]["name"] == "Aspas"
    assert items[0]["rating"] > items[1]["rating"]

    hist = await client.get(f"/users/{items[0]['user_id']}/rating-history")
    assert hist.status_code == 200
    assert len(hist.json()) == 1
    assert hist.json()[0]["delta"] > 0

    scrims = await client.get(f"/scrims/suggestions?team_id={team_a['id']}&rating_range=200")
    assert scrims.status_code == 200
    assert len(scrims.json()) == 1
    assert scrims.json()[0]["team_id"] == team_b["id"]
