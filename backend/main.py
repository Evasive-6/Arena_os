"""ArenaOS FastAPI core application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import get_settings
from core.database import (
    close_mongo_connection,
    close_redis_connection,
    connect_to_mongo,
    connect_to_redis,
)
from core.logging import CorrelationIdMiddleware, configure_logging, get_logger
from core.metrics import MetricsMiddleware
from routers.admin import router as admin_router
from routers.auth import router as auth_router
from routers.health import router as health_router
from routers.matches import router as matches_router
from routers.notifications import router as notifications_router
from routers.payments import router as payments_router
from routers.ratings import router as ratings_router
from routers.teams import router as teams_router
from routers.tournaments import router as tournaments_router
from routers.users import router as users_router
from routers.ws import router as ws_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage database and Redis connections across application lifecycle."""
    logger = get_logger("arenaos.lifespan")
    logger.info("Starting ArenaOS API")
    await connect_to_mongo()
    await connect_to_redis()
    try:
        yield
    finally:
        await close_redis_connection()
        await close_mongo_connection()
        logger.info("ArenaOS API stopped")


def create_app(use_lifespan: bool = True) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Real-time esports tournament operating system.",
        lifespan=lifespan if use_lifespan else None,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(MetricsMiddleware)
    application.add_middleware(CorrelationIdMiddleware)

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(users_router)
    application.include_router(teams_router)
    application.include_router(tournaments_router)
    application.include_router(ratings_router)
    application.include_router(matches_router)
    application.include_router(notifications_router)
    application.include_router(ws_router)
    application.include_router(payments_router)
    application.include_router(admin_router)

    return application


app = create_app()
