"""Integration tests for team creation, invites, acceptance, and roster management."""

from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from core.database import get_database, get_redis
from main import create_app
from tests.fakes import FakeDatabase, FakeRedis


@pytest_asyncio.fixture
async def team_client() -> AsyncIterator[tuple[AsyncClient, FakeDatabase]]:
    db = FakeDatabase()
    redis = FakeRedis()
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis] = lambda: redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, db


async def _register_and_me(client: AsyncClient, name: str, email: str) -> tuple[str, str]:
    reg = await client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "Password123!"},
    )
    token = reg.json()["access_token"]
    me = await client.get("/users/me", headers={"Authorization": f"Bearer {token}"})
    return token, me.json()["id"]


async def test_team_lifecycle_invites_and_constraints(
    team_client: tuple[AsyncClient, FakeDatabase],
) -> None:
    client, _db = team_client
    cap_tok, _cap_id = await _register_and_me(client, "FNS", "fns@arenaos.gg")
    p2_tok, p2_id = await _register_and_me(client, "s0m", "som@arenaos.gg")

    # Create team
    create_resp = await client.post(
        "/teams",
        headers={"Authorization": f"Bearer {cap_tok}"},
        json={"name": "NRG Esports", "game": "valorant"},
    )
    assert create_resp.status_code == 201
    team = create_resp.json()
    team_id = team["id"]
    assert team["rating"] == 1000

    # Captain cannot create a second team for the same game
    second_same_game = await client.post(
        "/teams",
        headers={"Authorization": f"Bearer {cap_tok}"},
        json={"name": "NRG Academy", "game": "valorant"},
    )
    assert second_same_game.status_code == 409

    # Non-captain cannot update or invite
    forbidden_patch = await client.patch(
        f"/teams/{team_id}",
        headers={"Authorization": f"Bearer {p2_tok}"},
        json={"name": "Hacked"},
    )
    assert forbidden_patch.status_code == 403

    # Captain invites p2 by email
    inv_resp = await client.post(
        f"/teams/{team_id}/invites",
        headers={"Authorization": f"Bearer {cap_tok}"},
        json={"email_or_name": "som@arenaos.gg"},
    )
    assert inv_resp.status_code == 200
    assert inv_resp.json()["invites"][0]["status"] == "pending"

    # p2 accepts invite
    acc_resp = await client.post(
        f"/teams/{team_id}/invites/{p2_id}/accept",
        headers={"Authorization": f"Bearer {p2_tok}"},
    )
    assert acc_resp.status_code == 200
    assert p2_id in acc_resp.json()["members"]
    assert acc_resp.json()["invites"][0]["status"] == "accepted"

    # Captain renames team
    rename_resp = await client.patch(
        f"/teams/{team_id}",
        headers={"Authorization": f"Bearer {cap_tok}"},
        json={"name": "NRG Valorant"},
    )
    assert rename_resp.status_code == 200
    assert rename_resp.json()["name"] == "NRG Valorant"

    # Captain removes p2
    rem_resp = await client.delete(
        f"/teams/{team_id}/members/{p2_id}",
        headers={"Authorization": f"Bearer {cap_tok}"},
    )
    assert rem_resp.status_code == 200
    assert p2_id not in rem_resp.json()["members"]
