"""
MongoDB async connection using Motor.
"""
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from config import settings
import logging

logger = logging.getLogger(__name__)

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


async def connect_mongo():
    global _client, _db
    _client = AsyncIOMotorClient(settings.MONGO_URI)
    _db = _client[settings.MONGO_DB_NAME]
    # Create indexes
    await _db.tenders.create_index("tender_id", unique=True)
    await _db.tenders.create_index("deadline")
    await _db.tenders.create_index("sector")
    await _db.tenders.create_index("state")
    await _db.tenders.create_index("opportunity_score")
    await _db.tenders.create_index("source_url", unique=True)
    await _db.vendors.create_index("vendor_id", unique=True)
    await _db.vendors.create_index("sectors")
    await _db.user_profiles.create_index("user_id", unique=True)
    await _db.user_alerts.create_index("user_id")
    logger.info(f"MongoDB connected: {settings.MONGO_DB_NAME}")


async def close_mongo():
    global _client
    if _client:
        _client.close()


def get_db() -> AsyncIOMotorDatabase:
    if _db is None:
        raise RuntimeError("MongoDB not connected. Call connect_mongo() first.")
    return _db
