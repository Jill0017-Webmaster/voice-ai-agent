"""MongoDB helper functions for transcripts, extracted JSON, and agent decision logs."""

from datetime import datetime, timezone
from typing import Any

from pymongo import MongoClient
from pymongo.database import Database

from app.config import get_settings


def get_mongo_db() -> Database:
    settings = get_settings()
    client = MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=5000)
    return client[settings.mongo_db]


def save_transcript(
    visit_id: int | None,
    customer_id: int,
    messages: list[dict[str, str]],
    channel: str = "text_simulation",
) -> str:
    db = get_mongo_db()
    doc = {
        "visit_id": visit_id,
        "customer_id": customer_id,
        "channel": channel,
        "messages": messages,
        "updated_at": datetime.now(timezone.utc),
    }
    res = db.transcripts.insert_one(doc)
    return str(res.inserted_id)


def save_extracted_json(
    visit_id: int | None,
    customer_id: int,
    raw_text: str,
    extracted: dict[str, Any],
) -> str:
    db = get_mongo_db()
    doc = {
        "visit_id": visit_id,
        "customer_id": customer_id,
        "raw_text": raw_text,
        "extracted": extracted,
        "created_at": datetime.now(timezone.utc),
    }
    res = db.extracted_json.insert_one(doc)
    return str(res.inserted_id)


def save_decision_log(
    visit_id: int | None,
    customer_id: int,
    action: str,
    needs_human: bool,
    reason: str,
    metadata: dict[str, Any] | None = None,
) -> str:
    db = get_mongo_db()
    doc = {
        "visit_id": visit_id,
        "customer_id": customer_id,
        "action": action,
        "needs_human": needs_human,
        "reason": reason,
        "metadata": metadata or {},
        "created_at": datetime.now(timezone.utc),
    }
    res = db.agent_decision_logs.insert_one(doc)
    return str(res.inserted_id)


def find_human_handoff_cases(limit: int = 20) -> list[dict[str, Any]]:
    db = get_mongo_db()
    cursor = (
        db.agent_decision_logs.find({"needs_human": True})
        .sort("created_at", -1)
        .limit(limit)
    )
    results = []
    for doc in cursor:
        doc["_id"] = str(doc["_id"])
        results.append(doc)
    return results
