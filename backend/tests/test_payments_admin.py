"""Integration tests for Razorpay payments, idempotent webhooks, refunds, and admin routes."""

import hashlib
import hmac
import json
from collections.abc import AsyncIterator

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from core.config import get_settings
from core.database import get_database, get_redis
from core.security import create_access_token
from main import create_app
from tests.fakes import FakeDatabase, FakeRedis


@pytest_asyncio.fixture
async def pay_client() -> AsyncIterator[tuple[AsyncClient, FakeDatabase]]:
    db = FakeDatabase()
    redis = FakeRedis()
    app = create_app(use_lifespan=False)
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis] = lambda: redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac, db


async def test_payment_order_idempotent_webhook_and_admin_refund(
    pay_client: tuple[AsyncClient, FakeDatabase],
) -> None:
    client, db = pay_client
    settings = get_settings()

    org_tok = (
        await client.post(
            "/auth/register",
            json={
                "name": "OrgPay",
                "email": "orgpay@arenaos.gg",
                "password": "Password123!",
                "role": "organizer",
            },
        )
    ).json()["access_token"]
    cap_tok = (
        await client.post(
            "/auth/register",
            json={"name": "CapPay", "email": "cappay@arenaos.gg", "password": "Password123!"},
        )
    ).json()["access_token"]

    team = (
        await client.post(
            "/teams",
            headers={"Authorization": f"Bearer {cap_tok}"},
            json={"name": "PayTeam", "game": "bgmi"},
        )
    ).json()

    tourney = (
        await client.post(
            "/tournaments",
            headers={"Authorization": f"Bearer {org_tok}"},
            json={
                "title": "BGMI Paid Cup",
                "game": "bgmi",
                "max_teams": 16,
                "team_size": 1,
                "entry_fee": 50000,
            },
        )
    ).json()
    await client.patch(
        f"/tournaments/{tourney['id']}",
        headers={"Authorization": f"Bearer {org_tok}"},
        json={"status": "registration_open"},
    )

    # Registering without payment flags payment_required
    reg = await client.post(
        f"/tournaments/{tourney['id']}/register",
        headers={"Authorization": f"Bearer {cap_tok}"},
        json={"team_id": team["id"]},
    )
    assert reg.json()["payment_required"] is True
    assert reg.json()["registered"] is False

    # Create order with idempotency key (twice -> same order returned)
    o1 = await client.post(
        "/payments/create-order",
        headers={"Authorization": f"Bearer {cap_tok}"},
        json={
            "tournament_id": tourney["id"],
            "team_id": team["id"],
            "idempotency_key": "idem-key-001",
        },
    )
    o2 = await client.post(
        "/payments/create-order",
        headers={"Authorization": f"Bearer {cap_tok}"},
        json={
            "tournament_id": tourney["id"],
            "team_id": team["id"],
            "idempotency_key": "idem-key-001",
        },
    )
    assert o1.status_code == 200
    assert o1.json()["id"] == o2.json()["id"]
    order_id = o1.json()["razorpay_order_id"]

    # Webhook signature check
    webhook_body = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {"entity": {"id": "pay_rzp_999", "order_id": order_id}}
            },
        }
    ).encode("utf-8")
    sig = hmac.new(
        settings.razorpay_webhook_secret.encode(),
        webhook_body,
        hashlib.sha256,
    ).hexdigest()

    # Invalid signature rejected
    bad_wh = await client.post(
        "/payments/webhook",
        content=webhook_body,
        headers={"X-Razorpay-Signature": "bad-sig"},
    )
    assert bad_wh.status_code == 400

    # Valid webhook twice -> idempotent, team registered only once
    wh1 = await client.post(
        "/payments/webhook",
        content=webhook_body,
        headers={"X-Razorpay-Signature": sig},
    )
    wh2 = await client.post(
        "/payments/webhook",
        content=webhook_body,
        headers={"X-Razorpay-Signature": sig},
    )
    assert wh1.status_code == 200
    assert wh2.status_code == 200

    t_after = (await client.get(f"/tournaments/{tourney['id']}")).json()
    assert t_after["registered_teams"] == [team["id"]]

    # Non-admin blocked from admin endpoints
    non_admin = await client.get(
        "/admin/users",
        headers={"Authorization": f"Bearer {cap_tok}"},
    )
    assert non_admin.status_code == 403

    # Seed an admin user and refund payment
    await db.users.insert_one(
        {
            "id": "admin-1",
            "name": "Admin",
            "email": "admin@arenaos.gg",
            "password_hash": "x",
            "role": "admin",
            "game_handles": {},
            "rating": 1000,
            "is_active": True,
            "created_at": tourney["created_at"],
        }
    )
    admin_tok = create_access_token("admin-1", "admin")

    refund = await client.post(
        "/admin/refunds",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"payment_id": o1.json()["id"], "reason": "Tournament cancelled"},
    )
    assert refund.status_code == 200
    assert refund.json()["status"] == "refunded"

    audit = await client.get(
        "/admin/audit-log",
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert audit.status_code == 200
    assert len(audit.json()) == 1
    assert audit.json()[0]["action"] == "payment_refunded"
