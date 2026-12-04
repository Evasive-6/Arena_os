"""In-app notification routes."""

from typing import Any

from fastapi import APIRouter, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase

from core.database import get_database
from core.deps import get_current_user
from services.notification_service import (
    NotificationPublic,
    list_notifications,
    mark_notification_read,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/me", response_model=list[NotificationPublic])
async def my_notifications_endpoint(
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> list[NotificationPublic]:
    return await list_notifications(db, current_user["id"])


@router.post("/{notification_id}/read", response_model=NotificationPublic)
async def mark_read_endpoint(
    notification_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
) -> NotificationPublic:
    return await mark_notification_read(db, current_user["id"], notification_id)
