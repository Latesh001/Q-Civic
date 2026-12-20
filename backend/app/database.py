from pymongo import MongoClient

from .config import settings
from .mongo_odm import MongoSession, Session, ensure_mongo_indexes, func

mongo_client = MongoClient(
    settings.MONGODB_URI,
    tz_aware=True,
    serverSelectionTimeoutMS=5000,
)
mongo_db = mongo_client[settings.MONGODB_DB_NAME]


def SessionLocal() -> MongoSession:
    return MongoSession(mongo_db)


def init_mongo_db() -> None:
    from . import models  # noqa: F401

    ensure_mongo_indexes(mongo_db)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
