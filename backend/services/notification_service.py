"""In-app notification service."""

import uuid
from typing import Any

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel
from redis.asyncio import Redis

from models.common import utc_now


class NotificationPublic(BaseModel):
    id: str
    user_id: str
    type: str
    message: str
    read: bool
    created_at: Any


async def create_notification(
    db: AsyncIOMotorDatabase,
    redis: Redis | None,
    user_id: str,
    notif_type: str,
    message: str,
    tournament_id: str | None = None,
) -> dict[str, Any]:
    """Store an in-app notification and optionally publish over Redis."""
    doc = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "type": notif_type,
        "message": message,
        "read": False,
        "created_at": utc_now(),
    }
    await db.notifications.insert_one(doc)
    if redis is not None and tournament_id:
        import json

        await redis.publish(
            f"ws:tournament:{tournament_id}",
            json.dumps(
                {
                    "event": "notification",
                    "payload": {"user_id": user_id, "type": notif_type, "message": message},
                }
            ),
        )
    return doc


async def list_notifications(db: AsyncIOMotorDatabase, user_id: str) -> list[NotificationPublic]:
    docs = (
        await db.notifications.find({"user_id": user_id})
        .sort("created_at", -1)
        .to_list(length=50)
    )
    return [NotificationPublic.model_validate(d) for d in docs]


async def mark_notification_read(
    db: AsyncIOMotorDatabase,
    user_id: str,
    notification_id: str,
) -> NotificationPublic:
    doc = await db.notifications.find_one({"id": notification_id, "user_id": user_id})
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )
    await db.notifications.update_one({"id": notification_id}, {"$set": {"read": True}})
    doc["read"] = True
    return NotificationPublic.model_validate(doc)
