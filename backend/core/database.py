"""MongoDB (Motor) and Redis async connection management and index setup."""


from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING
from redis.asyncio import Redis

from core.config import get_settings
from core.logging import get_logger

logger = get_logger("arenaos.database")


class DatabaseManager:
    """Holds shared async MongoDB and Redis client instances."""

    mongo_client: AsyncIOMotorClient | None = None
    db: AsyncIOMotorDatabase | None = None
    redis: Redis | None = None


db_manager = DatabaseManager()


async def connect_to_mongo() -> None:
    """Initialize Motor client and ensure required collection indexes exist."""
    settings = get_settings()
    db_manager.mongo_client = AsyncIOMotorClient(
        settings.mongo_uri,
        serverSelectionTimeoutMS=5000,
    )
    db_manager.db = db_manager.mongo_client[settings.mongo_db_name]
    await ensure_indexes(db_manager.db)
    logger.info("Connected to MongoDB")


async def close_mongo_connection() -> None:
    """Close Motor client on application shutdown."""
    if db_manager.mongo_client is not None:
        db_manager.mongo_client.close()
        db_manager.mongo_client = None
        db_manager.db = None
        logger.info("Closed MongoDB connection")


async def connect_to_redis() -> None:
    """Initialize async Redis client."""
    settings = get_settings()
    db_manager.redis = Redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=5,
    )
    logger.info("Initialized Redis client")


async def close_redis_connection() -> None:
    """Close async Redis client on application shutdown."""
    if db_manager.redis is not None:
        await db_manager.redis.aclose()
        db_manager.redis = None
        logger.info("Closed Redis connection")


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create database indexes for core ArenaOS collections."""
    await db.users.create_index([("email", ASCENDING)], unique=True, name="uq_users_email")
    await db.users.create_index([("rating", DESCENDING)], name="idx_users_rating")

    await db.teams.create_index([("name", ASCENDING)], unique=True, name="uq_teams_name")
    await db.teams.create_index([("game", ASCENDING)], name="idx_teams_game")
    await db.teams.create_index([("members", ASCENDING)], name="idx_teams_members")

    await db.tournaments.create_index(
        [("game", ASCENDING), ("status", ASCENDING), ("start_time", ASCENDING)],
        name="idx_tournaments_filter",
    )
    await db.tournaments.create_index([("organizer_id", ASCENDING)], name="idx_tournaments_org")

    await db.matches.create_index(
        [("tournament_id", ASCENDING), ("round", ASCENDING), ("position", ASCENDING)],
        name="idx_matches_tournament_pos",
    )

    await db.payments.create_index(
        [("razorpay_order_id", ASCENDING)],
        unique=True,
        name="uq_payments_order_id",
    )
    await db.payments.create_index(
        [("idempotency_key", ASCENDING)],
        unique=True,
        sparse=True,
        name="uq_payments_idempotency",
    )
    await db.payments.create_index([("user_id", ASCENDING)], name="idx_payments_user")

    await db.notifications.create_index(
        [("user_id", ASCENDING), ("read", ASCENDING), ("created_at", DESCENDING)],
        name="idx_notifications_user",
    )
    await db.audit_logs.create_index(
        [("entity", ASCENDING), ("entity_id", ASCENDING), ("created_at", DESCENDING)],
        name="idx_audit_entity",
    )


def get_database() -> AsyncIOMotorDatabase:
    """FastAPI dependency returning active MongoDB database."""
    if db_manager.db is None:
        raise RuntimeError("MongoDB database is not initialized")
    return db_manager.db


def get_redis() -> Redis:
    """FastAPI dependency returning active Redis client."""
    if db_manager.redis is None:
        raise RuntimeError("Redis client is not initialized")
    return db_manager.redis
