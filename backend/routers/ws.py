"""WebSocket endpoints for real-time tournament bracket & match updates."""

import asyncio
import contextlib
from typing import Any

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel
from redis.asyncio import Redis

from core.database import get_database, get_redis
from core.deps import get_current_user
from core.security import TokenError, create_ws_token, decode_token
from services.realtime import heartbeat_loop, tournament_channel, ws_manager
from services.tournament_service import get_tournament_bracket

router = APIRouter(prefix="/ws", tags=["realtime"])


class WsTokenResponse(BaseModel):
    ws_token: str
    expires_in: int = 60


@router.post("/token", response_model=WsTokenResponse)
async def issue_ws_token(
    tournament_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),  # noqa: B008
) -> WsTokenResponse:
    """Issue a short-lived WebSocket authentication token."""
    return WsTokenResponse(ws_token=create_ws_token(current_user["id"], tournament_id))


@router.websocket("/tournaments/{tournament_id}")
async def tournament_ws(
    websocket: WebSocket,
    tournament_id: str,
    token: str = Query(...),  # noqa: B008
    db: AsyncIOMotorDatabase = Depends(get_database),  # noqa: B008
    redis: Redis = Depends(get_redis),  # noqa: B008
) -> None:
    """Authenticated WebSocket stream with initial state resync and Redis pub/sub fan-out."""
    try:
        claims = decode_token(token, expected_type="ws")
    except TokenError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    if claims.get("tournament_id") != tournament_id:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await ws_manager.connect(tournament_id, websocket)

    # Initial state resync on connect/reconnect
    try:
        bracket_view = await get_tournament_bracket(db, tournament_id, redis=redis)
        await websocket.send_json(
            {"event": "resync", "payload": bracket_view.model_dump(mode="json")}
        )
    except Exception:
        pass

    hb_task = asyncio.create_task(heartbeat_loop(websocket))
    pubsub_task = None

    if hasattr(redis, "pubsub"):
        pubsub = redis.pubsub()
        await pubsub.subscribe(tournament_channel(tournament_id))

        async def _forward_pubsub() -> None:
            async for msg in pubsub.listen():
                if msg.get("type") == "message":
                    await websocket.send_text(str(msg["data"]))

        pubsub_task = asyncio.create_task(_forward_pubsub())

    try:
        while True:
            text = await websocket.receive_text()
            if text == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        hb_task.cancel()
        if pubsub_task is not None:
            pubsub_task.cancel()
        with contextlib.suppress(Exception):
            await hb_task
        ws_manager.disconnect(tournament_id, websocket)
