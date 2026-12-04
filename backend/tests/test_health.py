"""Tests for health check, correlation IDs, and metrics endpoints."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import AsyncClient

from core.database import db_manager


@pytest.fixture(autouse=True)
def cleanup_db_manager() -> None:
    yield
    db_manager.mongo_client = None
    db_manager.db = None
    db_manager.redis = None


@pytest.mark.asyncio
async def test_health_ok_when_mongo_and_redis_up(client: AsyncClient) -> None:
    mongo_client = MagicMock()
    mongo_client.admin.command = AsyncMock(return_value={"ok": 1})
    redis_client = MagicMock()
    redis_client.ping = AsyncMock(return_value=True)

    db_manager.mongo_client = mongo_client
    db_manager.redis = redis_client

    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["checks"]["api"]["status"] == "ok"
    assert data["checks"]["mongodb"]["status"] == "ok"
    assert data["checks"]["redis"]["status"] == "ok"


@pytest.mark.asyncio
async def test_health_degraded_when_mongo_down(client: AsyncClient) -> None:
    mongo_client = MagicMock()
    mongo_client.admin.command = AsyncMock(side_effect=RuntimeError("mongo unreachable"))
    redis_client = MagicMock()
    redis_client.ping = AsyncMock(return_value=True)

    db_manager.mongo_client = mongo_client
    db_manager.redis = redis_client

    resp = await client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["checks"]["mongodb"]["status"] == "down"
    assert data["checks"]["redis"]["status"] == "ok"


@pytest.mark.asyncio
async def test_health_degraded_when_redis_down(client: AsyncClient) -> None:
    mongo_client = MagicMock()
    mongo_client.admin.command = AsyncMock(return_value={"ok": 1})
    redis_client = MagicMock()
    redis_client.ping = AsyncMock(side_effect=ConnectionError("redis down"))

    db_manager.mongo_client = mongo_client
    db_manager.redis = redis_client

    resp = await client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["checks"]["mongodb"]["status"] == "ok"
    assert data["checks"]["redis"]["status"] == "down"


@pytest.mark.asyncio
async def test_correlation_id_propagated_and_generated(client: AsyncClient) -> None:
    resp_custom = await client.get("/metrics", headers={"X-Correlation-ID": "trace-123"})
    assert resp_custom.status_code == 200
    assert resp_custom.headers.get("X-Correlation-ID") == "trace-123"

    resp_auto = await client.get("/metrics")
    assert resp_auto.status_code == 200
    assert resp_auto.headers.get("X-Correlation-ID")
    assert resp_auto.headers.get("X-Correlation-ID") != "trace-123"


@pytest.mark.asyncio
async def test_metrics_records_requests(client: AsyncClient) -> None:
    await client.get("/health")
    resp = await client.get("/metrics")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_requests"] >= 1
    assert "/health" in data["requests_by_path"]
