"""Integration tests for auth endpoints, refresh rotation, profile, and RBAC."""

from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from core.database import get_database, get_redis
from main import create_app
from tests.fakes import FakeDatabase, FakeRedis


@pytest_asyncio.fixture
async def auth_client() -> AsyncIterator[tuple[AsyncClient, FakeDatabase, FakeRedis]]:
    db = FakeDatabase()
    redis = FakeRedis()
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis] = lambda: redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, db, redis


async def test_register_login_me_and_patch_flow(
    auth_client: tuple[AsyncClient, FakeDatabase, FakeRedis],
) -> None:
    client, _db, _redis = auth_client

    reg_resp = await client.post(
        "/auth/register",
        json={
            "name": "TenZ",
            "email": "tenz@arenaos.gg",
            "password": "SuperSecretPassword1!",
            "role": "player",
            "game_handles": {"valorant": "TenZ#NA1"},
        },
    )
    assert reg_resp.status_code == 201
    tokens = reg_resp.json()
    assert tokens["access_token"]
    assert tokens["refresh_token"]

    # Duplicate email rejected
    dup_resp = await client.post(
        "/auth/register",
        json={
            "name": "TenZ2",
            "email": "tenz@arenaos.gg",
            "password": "SuperSecretPassword1!",
        },
    )
    assert dup_resp.status_code == 409

    # Self-registering as admin forbidden
    admin_resp = await client.post(
        "/auth/register",
        json={
            "name": "Root",
            "email": "root@arenaos.gg",
            "password": "SuperSecretPassword1!",
            "role": "admin",
        },
    )
    assert admin_resp.status_code == 403

    # GET /users/me
    me_resp = await client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "tenz@arenaos.gg"
    assert me_resp.json()["rating"] == 1000

    # PATCH /users/me
    patch_resp = await client.patch(
        "/users/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={"name": "Tyson", "game_handles": {"valorant": "TenZ#0001"}},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Tyson"
    assert patch_resp.json()["game_handles"]["valorant"] == "TenZ#0001"


async def test_login_refresh_rotation_and_logout(
    auth_client: tuple[AsyncClient, FakeDatabase, FakeRedis],
) -> None:
    client, _db, _redis = auth_client

    await client.post(
        "/auth/register",
        json={
            "name": "ScreaM",
            "email": "scream@arenaos.gg",
            "password": "HeadshotPassword1!",
            "role": "organizer",
        },
    )

    login_resp = await client.post(
        "/auth/login",
        json={"email": "scream@arenaos.gg", "password": "HeadshotPassword1!"},
    )
    assert login_resp.status_code == 200
    pair1 = login_resp.json()

    # Wrong password rejected
    bad_login = await client.post(
        "/auth/login",
        json={"email": "scream@arenaos.gg", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Refresh succeeds and rotates token
    ref_resp = await client.post(
        "/auth/refresh",
        json={"refresh_token": pair1["refresh_token"]},
    )
    assert ref_resp.status_code == 200
    pair2 = ref_resp.json()
    assert pair2["refresh_token"] != pair1["refresh_token"]

    # Replaying old refresh token fails and revokes family
    replay_resp = await client.post(
        "/auth/refresh",
        json={"refresh_token": pair1["refresh_token"]},
    )
    assert replay_resp.status_code == 401

    # Newer token in same family is now also revoked
    revoked_resp = await client.post(
        "/auth/refresh",
        json={"refresh_token": pair2["refresh_token"]},
    )
    assert revoked_resp.status_code == 401

    # Login again and logout
    pair3 = (
        await client.post(
            "/auth/login",
            json={"email": "scream@arenaos.gg", "password": "HeadshotPassword1!"},
        )
    ).json()
    out_resp = await client.post(
        "/auth/logout",
        json={"refresh_token": pair3["refresh_token"]},
    )
    assert out_resp.status_code == 204
    after_logout = await client.post(
        "/auth/refresh",
        json={"refresh_token": pair3["refresh_token"]},
    )
    assert after_logout.status_code == 401


async def test_unauthenticated_me_returns_401(
    auth_client: tuple[AsyncClient, FakeDatabase, FakeRedis],
) -> None:
    client, _db, _redis = auth_client
    resp = await client.get("/users/me")
    assert resp.status_code == 401
