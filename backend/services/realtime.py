"""Real-time WebSocket manager and Redis pub/sub event publisher."""

import asyncio
import contextlib
import json
from collections import defaultdict
from typing import Any

from fastapi import WebSocket
from redis.asyncio import Redis


def tournament_channel(tournament_id: str) -> str:
    return f"ws:tournament:{tournament_id}"


async def publish_tournament_event(
    redis: Redis | None,
    tournament_id: str,
    event: str,
    payload: dict[str, Any],
) -> None:
    """Publish a real-time event to Redis pub/sub for fan-out across API instances."""
    if redis is None:
        return
    await redis.publish(
        tournament_channel(tournament_id),
        json.dumps({"event": event, "payload": payload}, default=str),
    )


class TournamentConnectionManager:
    """Manages active WebSocket clients per tournament with heartbeat pings."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, tournament_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[tournament_id].add(websocket)

    def disconnect(self, tournament_id: str, websocket: WebSocket) -> None:
        self._connections[tournament_id].discard(websocket)
        if not self._connections[tournament_id]:
            self._connections.pop(tournament_id, None)

    async def broadcast_local(self, tournament_id: str, message: str) -> None:
        for ws in list(self._connections.get(tournament_id, ())):
            with contextlib.suppress(Exception):
                await ws.send_text(message)


ws_manager = TournamentConnectionManager()


async def heartbeat_loop(websocket: WebSocket, interval_seconds: float = 25.0) -> None:
    """Send periodic heartbeat pings to detect stale WebSocket connections."""
    while True:
        await asyncio.sleep(interval_seconds)
        await websocket.send_json({"event": "ping"})
