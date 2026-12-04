"""Payment routes: Razorpay orders, verification, idempotent webhook, and history."""

from typing import Any

from fastapi import APIRouter, Depends, Header, Request
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from core.database import get_database, get_redis
from core.deps import get_current_user
from schemas.payment import CreateOrderRequest, PaymentPublic, VerifyPaymentRequest
from services.payment_service import (
    create_payment_order,
    list_my_payments,
    process_razorpay_webhook,
    verify_payment_checkout,
)

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("/create-order", response_model=PaymentPublic)
async def create_order_endpoint(
    payload: CreateOrderRequest,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> PaymentPublic:
    return await create_payment_order(db, current_user["id"], payload)


@router.post("/verify", response_model=PaymentPublic)
async def verify_payment_endpoint(
    payload: VerifyPaymentRequest,
    _current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> PaymentPublic:
    return await verify_payment_checkout(db, redis, payload)


@router.post("/webhook")
async def razorpay_webhook_endpoint(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> dict[str, str]:
    raw_body = await request.body()
    return await process_razorpay_webhook(db, redis, raw_body, x_razorpay_signature)


@router.get("/me", response_model=list[PaymentPublic])
async def my_payments_endpoint(
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[PaymentPublic]:
    return await list_my_payments(db, current_user["id"])
