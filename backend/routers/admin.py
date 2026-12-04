"""Admin routes: user management, refunds, and audit log."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from redis.asyncio import Redis

from core.database import get_database, get_redis
from core.deps import require_admin
from schemas.auth import UserPublic
from schemas.payment import AdminUserPatchRequest, AuditLogPublic, PaymentPublic, RefundRequest
from services.audit_service import record_audit_log
from services.auth_service import _to_user_public
from services.payment_service import refund_payment

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserPublic])
async def admin_list_users(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    _admin: dict[str, Any] = Depends(require_admin),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[UserPublic]:
    skip = (page - 1) * limit
    docs = (
        await db.users.find({})
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
        .to_list(length=limit)
    )
    return [_to_user_public(d) for d in docs]


@router.patch("/users/{user_id}", response_model=UserPublic)
async def admin_patch_user(
    user_id: str,
    payload: AdminUserPatchRequest,
    admin: dict[str, Any] = Depends(require_admin),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> UserPublic:
    user_doc = await db.users.find_one({"id": user_id})
    if user_doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    before = {"role": user_doc["role"], "is_active": user_doc.get("is_active", True)}
    updates: dict[str, Any] = {}
    if payload.role is not None:
        updates["role"] = payload.role.value
    if payload.is_active is not None:
        updates["is_active"] = payload.is_active

    if updates:
        await db.users.update_one({"id": user_id}, {"$set": updates})
        await record_audit_log(
            db,
            actor_id=admin["id"],
            action="admin_user_updated",
            entity="user",
            entity_id=user_id,
            before=before,
            after=updates,
        )

    updated = await db.users.find_one({"id": user_id})
    return _to_user_public(updated)


@router.post("/refunds", response_model=PaymentPublic)
async def admin_refund_payment(
    payload: RefundRequest,
    admin: dict[str, Any] = Depends(require_admin),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> PaymentPublic:
    return await refund_payment(db, redis, payload.payment_id, admin["id"], payload.reason)


@router.get("/audit-log", response_model=list[AuditLogPublic])
async def admin_audit_log(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    _admin: dict[str, Any] = Depends(require_admin),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[AuditLogPublic]:
    skip = (page - 1) * limit
    docs = (
        await db.audit_logs.find({})
        .sort("created_at", -1)
        .skip(skip)
        .limit(limit)
        .to_list(length=limit)
    )
    return [AuditLogPublic.model_validate(d) for d in docs]
