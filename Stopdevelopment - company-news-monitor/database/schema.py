"""MongoDB schema definitions and index initialization."""

from __future__ import annotations

import os
from typing import Dict

from pymongo import ASCENDING, DESCENDING, IndexModel, MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import PyMongoError

DEFAULT_MONGODB_URI = "mongodb://localhost:27017"

# Environment-based database naming
ENV = os.getenv("ENVIRONMENT", "production")  # development, production, test
BASE_DATABASE_NAME = "company_news_monitor"
DATABASE_NAME = f"{BASE_DATABASE_NAME}_{ENV}" if ENV != "production" else BASE_DATABASE_NAME

_client: MongoClient | None = None


def get_mongo_client() -> MongoClient:
    """Return a cached MongoClient instance."""
    global _client
    if _client is None:
        mongo_uri = os.getenv("MONGODB_URI", DEFAULT_MONGODB_URI)
        _client = MongoClient(mongo_uri, tz_aware=True)
    return _client


def get_database() -> Database:
    """Return the primary database handle."""
    return get_mongo_client()[DATABASE_NAME]


def get_collections() -> Dict[str, Collection]:
    """Return the project's collections."""
    db = get_database()
    return {
        "companies": db["companies"],
        "news_articles": db["news_articles"],
        "run_logs": db["run_logs"],
    }


def initialize_indexes() -> None:
    """Create all required collection indexes."""
    collections = get_collections()

    try:
        collections["companies"].create_indexes(
            [
                IndexModel(
                    [("name", ASCENDING)],
                    name="uniq_company_name",
                    unique=True,
                ),
                IndexModel(
                    [("last_checked", DESCENDING)],
                    name="idx_company_last_checked",
                ),
                IndexModel(
                    [("last_researched_date", DESCENDING)],
                    name="idx_company_last_researched",
                ),
            ]
        )

        collections["news_articles"].create_indexes(
            [
                IndexModel(
                    [("url", ASCENDING)],
                    name="uniq_article_url",
                    unique=True,
                ),
                IndexModel(
                    [("company_id", ASCENDING), ("published_date", DESCENDING)],
                    name="idx_article_company_date",
                ),
                IndexModel(
                    [("fetched_date", DESCENDING)],
                    name="idx_article_fetched_date",
                ),
            ]
        )

        collections["run_logs"].create_indexes(
            [
                IndexModel(
                    [("run_date", DESCENDING)],
                    name="idx_run_date",
                ),
                IndexModel(
                    [("status", ASCENDING)],
                    name="idx_run_status",
                ),
            ]
        )
    except PyMongoError as exc:
        raise RuntimeError("Failed to initialize MongoDB indexes") from exc
