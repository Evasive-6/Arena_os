"""Integration tests for match reporting, concurrency, disputes, audit log, and WebSockets."""

from collections.abc import AsyncIterator

import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from core.database import get_database, get_redis
from main import create_app
from tests.fakes import FakeDatabase, FakeRedis


@pytest_asyncio.fixture
async def match_client() -> AsyncIterator[tuple[AsyncClient, FakeDatabase, FakeRedis]]:
    db = FakeDatabase()
    redis = FakeRedis()
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis] = lambda: redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, db, redis


async def _setup_two_team_tournament(
    client: AsyncClient,
) -> tuple[str, str, str, str, str]:
    org_tok = (
        await client.post(
            "/auth/register",
            json={
                "name": "Org",
                "email": "org_m@arenaos.gg",
                "password": "Password123!",
                "role": "organizer",
            },
        )
    ).json()["access_token"]
    c1_tok = (
        await client.post(
            "/auth/register",
            json={"name": "CapA", "email": "capa@arenaos.gg", "password": "Password123!"},
        )
    ).json()["access_token"]
    c2_tok = (
        await client.post(
            "/auth/register",
            json={"name": "CapB", "email": "capb@arenaos.gg", "password": "Password123!"},
        )
    ).json()["access_token"]

    t1 = (
        await client.post(
            "/teams",
            headers={"Authorization": f"Bearer {c1_tok}"},
            json={"name": "Team Alpha", "game": "valorant"},
        )
    ).json()["id"]
    t2 = (
        await client.post(
            "/teams",
            headers={"Authorization": f"Bearer {c2_tok}"},
            json={"name": "Team Beta", "game": "valorant"},
        )
    ).json()["id"]

    tid = (
        await client.post(
            "/tournaments",
            headers={"Authorization": f"Bearer {org_tok}"},
            json={
                "title": "Match Flow Cup",
                "game": "valorant",
                "format": "single_elim",
                "max_teams": 4,
                "team_size": 1,
            },
        )
    ).json()["id"]
    await client.patch(
        f"/tournaments/{tid}",
        headers={"Authorization": f"Bearer {org_tok}"},
        json={"status": "registration_open"},
    )
    await client.post(
        f"/tournaments/{tid}/register",
        headers={"Authorization": f"Bearer {c1_tok}"},
        json={"team_id": t1},
    )
    await client.post(
        f"/tournaments/{tid}/register",
        headers={"Authorization": f"Bearer {c2_tok}"},
        json={"team_id": t2},
    )
    bracket = (
        await client.post(
            f"/tournaments/{tid}/start",
            headers={"Authorization": f"Bearer {org_tok}"},
        )
    ).json()
    mid = bracket["matches"][0]["id"]
    return org_tok, c1_tok, c2_tok, tid, mid


async def test_report_optimistic_concurrency_and_confirm_flow(
    match_client: tuple[AsyncClient, FakeDatabase, FakeRedis],
) -> None:
    client, db, redis = match_client
    _org_tok, c1_tok, c2_tok, tid, mid = await _setup_two_team_tournament(client)

    # Stale expected_version fails with 409
    stale = await client.post(
        f"/matches/{mid}/report",
        headers={"Authorization": f"Bearer {c1_tok}"},
        json={"score_a": 13, "score_b": 8, "expected_version": 99},
    )
    assert stale.status_code == 409

    # Valid report succeeds
    rep = await client.post(
        f"/matches/{mid}/report",
        headers={"Authorization": f"Bearer {c1_tok}"},
        json={"score_a": 13, "score_b": 8, "expected_version": 1},
    )
    assert rep.status_code == 200
    assert rep.json()["status"] == "awaiting_confirmation"
    assert rep.json()["version"] == 2

    # Reporting captain cannot self-confirm
    self_conf = await client.post(
        f"/matches/{mid}/confirm",
        headers={"Authorization": f"Bearer {c1_tok}"},
    )
    assert self_conf.status_code == 403

    # Opposing captain sees notification and confirms
    notifs = await client.get(
        "/notifications/me",
        headers={"Authorization": f"Bearer {c2_tok}"},
    )
    assert notifs.status_code == 200
    assert len(notifs.json()) == 1

    conf = await client.post(
        f"/matches/{mid}/confirm",
        headers={"Authorization": f"Bearer {c2_tok}"},
    )
    assert conf.status_code == 200
    assert conf.json()["status"] == "completed"

    # Tournament marked completed & Redis events published
    t_resp = await client.get(f"/tournaments/{tid}")
    assert t_resp.json()["status"] == "completed"
    assert len(redis.published) >= 3
    assert await db.rating_history.count_documents({}) == 2


async def test_dispute_and_organizer_resolve_writes_audit_log(
    match_client: tuple[AsyncClient, FakeDatabase, FakeRedis],
) -> None:
    client, db, _redis = match_client
    org_tok, c1_tok, c2_tok, _tid, mid = await _setup_two_team_tournament(client)

    await client.post(
        f"/matches/{mid}/report",
        headers={"Authorization": f"Bearer {c1_tok}"},
        json={"score_a": 13, "score_b": 2, "expected_version": 1},
    )
    disp = await client.post(
        f"/matches/{mid}/dispute",
        headers={"Authorization": f"Bearer {c2_tok}"},
        json={"reason": "Incorrect screenshot uploaded"},
    )
    assert disp.status_code == 200
    assert disp.json()["status"] == "disputed"

    res = await client.post(
        f"/matches/{mid}/resolve",
        headers={"Authorization": f"Bearer {org_tok}"},
        json={"score_a": 10, "score_b": 13, "reason": "Verified replay"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "completed"
    assert await db.audit_logs.count_documents({"entity": "match"}) == 2


def test_websocket_token_and_resync() -> None:
    db = FakeDatabase()
    redis = FakeRedis()
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis] = lambda: redis

    with TestClient(app) as tc:
        tok = tc.post(
            "/auth/register",
            json={"name": "WSUser", "email": "ws@arenaos.gg", "password": "Password123!"},
        ).json()["access_token"]
        ws_tok = tc.post(
            "/ws/token?tournament_id=t-ws",
            headers={"Authorization": f"Bearer {tok}"},
        ).json()["ws_token"]

        with tc.websocket_connect(f"/ws/tournaments/t-ws?token={ws_tok}") as ws:
            ws.send_text("ping")
            msg = ws.receive_json()
            assert msg["event"] == "pong"
