"""Razorpay payment order creation, HMAC verification, idempotent webhooks, and refunds."""

import hashlib
import hmac
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from core.config import get_settings
from models.common import PaymentStatus, TournamentStatus, utc_now
from schemas.payment import CreateOrderRequest, PaymentPublic, VerifyPaymentRequest
from services.audit_service import record_audit_log
from services.notification_service import create_notification


def verify_razorpay_payment_signature(
    order_id: str,
    payment_id: str,
    signature: str,
    secret: str,
) -> bool:
    """Verify Razorpay checkout HMAC-SHA256 signature."""
    msg = f"{order_id}|{payment_id}".encode()
    expected = hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_razorpay_webhook_signature(
    raw_body: bytes,
    signature: str,
    webhook_secret: str,
) -> bool:
    """Verify Razorpay webhook HMAC-SHA256 signature."""
    expected = hmac.new(webhook_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _create_gateway_order(amount_paise: int, receipt: str) -> str:
    """Create an order via Razorpay SDK when configured, or return a test order ID."""
    settings = get_settings()
    if (
        settings.razorpay_key_id
        and settings.razorpay_key_secret
        and not settings.razorpay_key_id.endswith("placeholder")
        and not settings.razorpay_key_secret.startswith("replace-")
    ):
        import razorpay

        client = razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))
        order = client.order.create(
            {"amount": amount_paise, "currency": "INR", "receipt": receipt}
        )
        return str(order["id"])
    return f"order_{uuid.uuid4().hex[:16]}"


async def create_payment_order(
    db: AsyncIOMotorDatabase,
    user_id: str,
    payload: CreateOrderRequest,
) -> PaymentPublic:
    """Create a Razorpay order for tournament entry fee with idempotency protection."""
    existing = await db.payments.find_one({"idempotency_key": payload.idempotency_key})
    if existing is not None:
        return PaymentPublic.model_validate(existing)

    t_doc = await db.tournaments.find_one({"id": payload.tournament_id})
    if t_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tournament not found.")
    if t_doc["status"] != TournamentStatus.REGISTRATION_OPEN.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tournament registration is not open.",
        )

    entry_fee = int(t_doc.get("entry_fee", 0))
    if entry_fee <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This tournament does not require an entry fee.",
        )

    team_doc = await db.teams.find_one({"id": payload.team_id})
    if team_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found.")
    if team_doc["captain_id"] != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the team captain can pay the entry fee.",
        )
    if team_doc["game"] != t_doc["game"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Team game does not match tournament game.",
        )
    if len(team_doc.get("members", [])) != int(t_doc["team_size"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Team size must be {t_doc['team_size']} to register.",
        )

    registered = list(t_doc.get("registered_teams", []))
    if payload.team_id in registered:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Team is already registered for this tournament.",
        )
    if len(registered) >= int(t_doc["max_teams"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tournament has reached maximum capacity.",
        )

    payment_id = str(uuid.uuid4())
    order_id = _create_gateway_order(entry_fee, receipt=payment_id[:32])
    doc = {
        "id": payment_id,
        "user_id": user_id,
        "team_id": payload.team_id,
        "tournament_id": payload.tournament_id,
        "razorpay_order_id": order_id,
        "razorpay_payment_id": None,
        "amount": entry_fee,
        "status": PaymentStatus.CREATED.value,
        "idempotency_key": payload.idempotency_key,
        "created_at": utc_now(),
    }
    await db.payments.insert_one(doc)
    return PaymentPublic.model_validate(doc)


async def _complete_paid_registration(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    payment_doc: dict[str, Any],
    razorpay_payment_id: str,
) -> PaymentPublic:
    """Idempotently mark payment as paid and register the team."""
    if payment_doc["status"] == PaymentStatus.PAID.value:
        return PaymentPublic.model_validate(payment_doc)

    await db.payments.update_one(
        {"id": payment_doc["id"]},
        {
            "$set": {
                "status": PaymentStatus.PAID.value,
                "razorpay_payment_id": razorpay_payment_id,
            }
        },
    )

    t_doc = await db.tournaments.find_one({"id": payment_doc["tournament_id"]})
    if t_doc is not None and payment_doc["team_id"] not in t_doc.get("registered_teams", []):
        await db.tournaments.update_one(
            {"id": payment_doc["tournament_id"]},
            {"$push": {"registered_teams": payment_doc["team_id"]}},
        )

    if redis is not None:
        await redis.delete(f"cache:tournament:{payment_doc['tournament_id']}")

    await create_notification(
        db,
        redis,
        payment_doc["user_id"],
        "payment_confirmed",
        "Entry fee payment verified and team registered.",
        tournament_id=payment_doc["tournament_id"],
    )
    updated = await db.payments.find_one({"id": payment_doc["id"]})
    return PaymentPublic.model_validate(updated)


async def verify_payment_checkout(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    payload: VerifyPaymentRequest,
) -> PaymentPublic:
    """Verify Razorpay checkout signature on the server and complete registration."""
    settings = get_settings()
    if not verify_razorpay_payment_signature(
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
        settings.razorpay_key_secret,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Razorpay payment signature.",
        )

    payment_doc = await db.payments.find_one({"razorpay_order_id": payload.razorpay_order_id})
    if payment_doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment order not found.",
        )

    return await _complete_paid_registration(db, redis, payment_doc, payload.razorpay_payment_id)


async def process_razorpay_webhook(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    raw_body: bytes,
    signature: str,
) -> dict[str, str]:
    """Verify Razorpay webhook signature and process event idempotently."""
    settings = get_settings()
    if not verify_razorpay_webhook_signature(raw_body, signature, settings.razorpay_webhook_secret):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook signature.",
        )

    event_data = json.loads(raw_body.decode("utf-8"))
    event_type = event_data.get("event", "")
    payment_entity = (
        event_data.get("payload", {}).get("payment", {}).get("entity", {})
    )
    order_id = payment_entity.get("order_id")
    rzp_payment_id = payment_entity.get("id", "")

    if not order_id:
        return {"status": "ignored"}

    payment_doc = await db.payments.find_one({"razorpay_order_id": order_id})
    if payment_doc is None:
        return {"status": "ignored"}

    if event_type in ("payment.captured", "order.paid"):
        await _complete_paid_registration(db, redis, payment_doc, rzp_payment_id)
        return {"status": "processed"}

    if event_type == "payment.failed" and payment_doc["status"] == PaymentStatus.CREATED.value:
        await db.payments.update_one(
            {"id": payment_doc["id"]},
            {"$set": {"status": PaymentStatus.FAILED.value}},
        )
        return {"status": "processed"}

    return {"status": "ignored"}


async def list_my_payments(db: AsyncIOMotorDatabase, user_id: str) -> list[PaymentPublic]:
    docs = (
        await db.payments.find({"user_id": user_id})
        .sort("created_at", -1)
        .to_list(length=100)
    )
    return [PaymentPublic.model_validate(d) for d in docs]


async def refund_payment(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    payment_id: str,
    actor_id: str,
    reason: str,
) -> PaymentPublic:
    """Refund a paid entry fee and record an audit log entry."""
    doc = await db.payments.find_one({"id": payment_id})
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found.")
    if doc["status"] != PaymentStatus.PAID.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only paid transactions can be refunded.",
        )

    await db.payments.update_one(
        {"id": payment_id},
        {"$set": {"status": PaymentStatus.REFUNDED.value}},
    )
    await db.tournaments.update_one(
        {"id": doc["tournament_id"]},
        {"$pull": {"registered_teams": doc["team_id"]}},
    )
    if redis is not None:
        await redis.delete(f"cache:tournament:{doc['tournament_id']}")

    await record_audit_log(
        db,
        actor_id=actor_id,
        action="payment_refunded",
        entity="payment",
        entity_id=payment_id,
        before={"status": PaymentStatus.PAID.value, "amount": doc["amount"]},
        after={"status": PaymentStatus.REFUNDED.value, "reason": reason},
    )
    updated = await db.payments.find_one({"id": payment_id})
    return PaymentPublic.model_validate(updated)
