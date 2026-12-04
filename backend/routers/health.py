"""Health and observability endpoints."""

import time
from typing import Any

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from core.config import get_settings
from core.database import db_manager
from core.metrics import metrics_registry

router = APIRouter(tags=["health"])


async def _check_mongo() -> dict[str, Any]:
    if db_manager.mongo_client is None:
        return {"status": "down", "detail": "not_initialized"}
    start = time.perf_counter()
    try:
        await db_manager.mongo_client.admin.command("ping")
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return {"status": "ok", "latency_ms": latency_ms}
    except Exception as exc:
        return {"status": "down", "detail": str(exc)}


async def _check_redis() -> dict[str, Any]:
    if db_manager.redis is None:
        return {"status": "down", "detail": "not_initialized"}
    start = time.perf_counter()
    try:
        pong = await db_manager.redis.ping()
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        if pong:
            return {"status": "ok", "latency_ms": latency_ms}
        return {"status": "down", "detail": "unexpected_ping_response"}
    except Exception as exc:
        return {"status": "down", "detail": str(exc)}


@router.get("/health")
async def health_check() -> JSONResponse:
    """Check API, MongoDB, and Redis readiness."""
    settings = get_settings()
    mongo_status = await _check_mongo()
    redis_status = await _check_redis()

    all_ok = mongo_status["status"] == "ok" and redis_status["status"] == "ok"
    http_status = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE

    return JSONResponse(
        status_code=http_status,
        content={
            "status": "ok" if all_ok else "degraded",
            "service": settings.app_name,
            "environment": settings.app_env,
            "checks": {
                "api": {"status": "ok"},
                "mongodb": mongo_status,
                "redis": redis_status,
            },
        },
    )


@router.get("/metrics")
async def get_metrics() -> dict[str, Any]:
    """Return basic request count and latency metrics."""
    return metrics_registry.snapshot()
