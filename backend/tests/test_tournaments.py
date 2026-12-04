"""Integration tests for tournament CRUD, registration, and bracket generation."""

from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from core.database import get_database, get_redis
from main import create_app
from tests.fakes import FakeDatabase, FakeRedis


@pytest_asyncio.fixture
async def tourney_client() -> AsyncIterator[tuple[AsyncClient, FakeDatabase]]:
    db = FakeDatabase()
    redis = FakeRedis()
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis] = lambda: redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, db


async def _reg(client: AsyncClient, name: str, email: str, role: str = "player") -> str:
    resp = await client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "Password123!", "role": role},
    )
    return resp.json()["access_token"]


async def test_tournament_create_register_and_start_bracket(
    tourney_client: tuple[AsyncClient, FakeDatabase],
) -> None:
    client, _db = tourney_client
    org_tok = await _reg(client, "Org", "org@arenaos.gg", role="organizer")
    p1_tok = await _reg(client, "Cap1", "cap1@arenaos.gg", role="player")
    p2_tok = await _reg(client, "Cap2", "cap2@arenaos.gg", role="player")

    # Player cannot create tournament
    forbidden = await client.post(
        "/tournaments",
        headers={"Authorization": f"Bearer {p1_tok}"},
        json={
            "title": "Unauthorized Cup",
            "game": "valorant",
            "max_teams": 8,
            "team_size": 1,
        },
    )
    assert forbidden.status_code == 403

    # Organizer creates tournament
    create_resp = await client.post(
        "/tournaments",
        headers={"Authorization": f"Bearer {org_tok}"},
        json={
            "title": "ArenaOS Valorant Open",
            "game": "valorant",
            "format": "single_elim",
            "max_teams": 8,
            "team_size": 1,
            "entry_fee": 0,
            "prize_pool": 50000,
        },
    )
    assert create_resp.status_code == 201
    tid = create_resp.json()["id"]
    assert create_resp.json()["status"] == "draft"

    # Open registration
    patch_resp = await client.patch(
        f"/tournaments/{tid}",
        headers={"Authorization": f"Bearer {org_tok}"},
        json={"status": "registration_open"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "registration_open"

    # Create two teams
    t1 = (
        await client.post(
            "/teams",
            headers={"Authorization": f"Bearer {p1_tok}"},
            json={"name": "Sentinels", "game": "valorant"},
        )
    ).json()["id"]
    t2 = (
        await client.post(
            "/teams",
            headers={"Authorization": f"Bearer {p2_tok}"},
            json={"name": "Fnatic", "game": "valorant"},
        )
    ).json()["id"]

    # Register both teams
    r1 = await client.post(
        f"/tournaments/{tid}/register",
        headers={"Authorization": f"Bearer {p1_tok}"},
        json={"team_id": t1},
    )
    assert r1.status_code == 200
    assert r1.json()["registered"] is True

    r2 = await client.post(
        f"/tournaments/{tid}/register",
        headers={"Authorization": f"Bearer {p2_tok}"},
        json={"team_id": t2},
    )
    assert r2.status_code == 200
    assert r2.json()["registered"] is True

    # Start tournament & verify bracket
    start_resp = await client.post(
        f"/tournaments/{tid}/start",
        headers={"Authorization": f"Bearer {org_tok}"},
    )
    assert start_resp.status_code == 200
    bracket = start_resp.json()
    assert bracket["tournament"]["status"] == "in_progress"
    assert len(bracket["matches"]) == 1
    assert bracket["matches"][0]["status"] == "ready"

    # Filter list
    list_resp = await client.get("/tournaments?game=valorant&status=in_progress")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
