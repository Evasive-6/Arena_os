"""Audit logging service for disputes and admin/organizer actions."""

import uuid
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

from models.common import utc_now


async def record_audit_log(
    db: AsyncIOMotorDatabase,
    actor_id: str,
    action: str,
    entity: str,
    entity_id: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
) -> dict[str, Any]:
    """Persist an immutable audit log entry."""
    entry = {
        "id": str(uuid.uuid4()),
        "actor_id": actor_id,
        "action": action,
        "entity": entity,
        "entity_id": entity_id,
        "before": before,
        "after": after,
        "created_at": utc_now(),
    }
    await db.audit_logs.insert_one(entry)
    return entry
