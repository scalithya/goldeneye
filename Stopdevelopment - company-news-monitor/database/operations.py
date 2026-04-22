"""Database operations for the Company News Monitor project."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, MutableMapping, Optional

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError, PyMongoError

from .schema import get_collections, get_database


class DatabaseOperationError(RuntimeError):
    """Raised when a database operation fails."""


def _serialize_document(document: MutableMapping[str, Any]) -> Dict[str, Any]:
    """Convert ObjectId instances to strings for external consumption."""
    serialized: Dict[str, Any] = {}
    for key, value in document.items():
        if isinstance(value, ObjectId):
            serialized[key] = str(value)
        elif isinstance(value, list):
            serialized[key] = [
                str(item) if isinstance(item, ObjectId) else item for item in value
            ]
        elif isinstance(value, dict):
            serialized[key] = _serialize_document(value)  # type: ignore[arg-type]
        else:
            serialized[key] = value
    return serialized


def _ensure_object_id(value: Any, field_name: str) -> ObjectId:
    """Convert a value to ObjectId, raising a helpful error when it fails."""
    if isinstance(value, ObjectId):
        return value

    if isinstance(value, str):
        try:
            return ObjectId(value)
        except Exception as exc:  # pragma: no cover - defensive branch
            msg = f"Invalid ObjectId value for '{field_name}'."
            raise DatabaseOperationError(msg) from exc

    msg = f"Expected ObjectId or str for '{field_name}', got {type(value)!r}."
    raise DatabaseOperationError(msg)


def _get_collection(name: str) -> Collection:
    """Retrieve a collection by name."""
    collections = get_collections()
    if name in collections:
        return collections[name]

    try:
        return get_database()[name]
    except PyMongoError as exc:
        raise DatabaseOperationError(f"Unknown collection '{name}'.") from exc


MAJOR_COMPANY_KEYWORDS = {
    "microsoft",
    "google",
    "alphabet",
    "amazon",
    "apple",
    "meta",
    "facebook",
    "ibm",
    "oracle",
    "salesforce",
    "sap",
    "dell",
    "cisco",
    "siemens",
    "ge",
    "general electric",
    "lockheed martin",
    "northrop",
    "raytheon",
    "accenture",
    "shopify",
    "tesla",
    "intel",
    "nvidia",
    "hpe",
    "adobe",
    "snowflake",
}


def _utc_now() -> datetime:
    """Return a naive UTC datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _normalize_datetime(value: Optional[datetime]) -> Optional[datetime]:
    """Convert aware datetimes to naive UTC for consistent comparisons."""
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def is_major_company(partner_name: Optional[str]) -> bool:
    """Heuristic for determining whether a partner is a major enterprise."""
    if not partner_name:
        return False

    normalized = partner_name.lower()
    if any(keyword in normalized for keyword in MAJOR_COMPANY_KEYWORDS):
        return True

    # Treat multi-word capitalized names as likely major partners (e.g., "Bank of America")
    capitalized_words = re.findall(r"\b[A-Z][a-zA-Z&]+\b", partner_name)
    return len(capitalized_words) >= 3


def parse_employee_count(employee_range: Optional[str]) -> int:
    """Parse an employee range string (e.g., '50-100', '500+') into an approximate count."""
    if not employee_range:
        return 0

    matches = re.findall(r"\d[\d,]*", employee_range)
    if not matches:
        return 0

    numbers = [int(match.replace(",", "")) for match in matches]
    if "+" in employee_range:
        return numbers[-1]

    if len(numbers) == 1:
        return numbers[0]

    return max(numbers)


def _to_number(value: Any) -> float:
    """Convert numeric-looking values to floats, ignoring formatting."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = re.sub(r"[^\d.]", "", value)
        try:
            return float(cleaned) if cleaned else 0.0
        except ValueError:
            return 0.0
    return 0.0


def _calculate_recency_weight(event_date: Optional[datetime]) -> float:
    """Compute an exponential decay weight that drops 10% per 30 days."""
    event_dt = _normalize_datetime(event_date)
    if event_dt is None:
        return 0.0

    days_old = max((_utc_now() - event_dt).days, 0)
    # Avoid extreme decay when fractionally older by using float exponent.
    return 0.90 ** (days_old / 30) if days_old else 1.0


def _ensure_company_document(company_id: str | ObjectId) -> Dict[str, Any]:
    """Fetch and return a company document, raising if not found."""
    companies = _get_collection("companies")
    object_id = _ensure_object_id(company_id, "company_id")

    try:
        company = companies.find_one({"_id": object_id})
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch company.") from exc

    if company is None:
        raise DatabaseOperationError(f"Company '{company_id}' not found.")
    return company


def get_event_count(company_id: str | ObjectId, *, days: int) -> int:
    """Return the number of events for a company within the provided time window."""
    if days <= 0:
        raise DatabaseOperationError("'days' must be a positive integer.")

    events = _get_collection("news_articles")
    object_id = _ensure_object_id(company_id, "company_id")
    cutoff = _utc_now() - timedelta(days=days)

    try:
        return events.count_documents(
            {"company_id": object_id, "event_date": {"$gte": cutoff}}
        )
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to count company events.") from exc


def get_recent_events(
    company_id: str | ObjectId, *, days: int
) -> List[Dict[str, Any]]:
    """Return a list of recent events sorted by recency."""
    if days <= 0:
        raise DatabaseOperationError("'days' must be a positive integer.")

    events = _get_collection("news_articles")
    object_id = _ensure_object_id(company_id, "company_id")
    cutoff = _utc_now() - timedelta(days=days)

    try:
        cursor = (
            events.find(
                {"company_id": object_id, "event_date": {"$gte": cutoff}}
            ).sort("event_date", DESCENDING)
        )
        return list(cursor)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch recent events.") from exc


def get_events_by_type(
    company_id: str | ObjectId, event_type: str, *, since_days: Optional[int] = None
) -> List[Dict[str, Any]]:
    """Return events of a specific type."""
    events = _get_collection("news_articles")
    object_id = _ensure_object_id(company_id, "company_id")
    query: Dict[str, Any] = {"company_id": object_id, "event_type": event_type}

    if since_days is not None:
        if since_days <= 0:
            raise DatabaseOperationError("'since_days' must be positive.")
        query["event_date"] = {"$gte": _utc_now() - timedelta(days=since_days)}

    try:
        cursor = events.find(query).sort("event_date", DESCENDING)
        return list(cursor)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch events by type.") from exc


def get_events_by_daterange(
    start_date: datetime, end_date: datetime
) -> List[Dict[str, Any]]:
    """Return events within a date range inclusive."""
    events = _get_collection("news_articles")
    normalized_start = _normalize_datetime(start_date)
    normalized_end = _normalize_datetime(end_date)

    if normalized_start is None or normalized_end is None:
        raise DatabaseOperationError("Start and end dates are required.")
    if normalized_start > normalized_end:
        raise DatabaseOperationError("Start date must be before end date.")

    try:
        # Query using published_date (articles) or event_date (events) for compatibility
        cursor = events.find({
            "$or": [
                {"published_date": {"$gte": normalized_start, "$lte": normalized_end}},
                {"event_date": {"$gte": normalized_start, "$lte": normalized_end}}
            ]
        }).sort([("published_date", DESCENDING), ("event_date", DESCENDING)])
        return list(cursor)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch events by date range.") from exc


def calculate_funding_velocity(
    company_id: str | ObjectId, months: int = 12
) -> float:
    """Estimate funding velocity in USD per month."""
    if months <= 0:
        raise DatabaseOperationError("'months' must be a positive integer.")

    events = get_events_by_type(company_id, "funding", since_days=months * 30)
    total_funding = sum(event.get("amount_usd", 0) or 0 for event in events)
    return total_funding / months if months else float(total_funding)


def apply_company_diversity(
    events_by_category: Dict[str, List[Dict[str, Any]]],
    *,
    max_per_company: int = 2,
) -> Dict[str, List[Dict[str, Any]]]:
    """Limit the number of events per company across categories."""
    company_counts: Dict[ObjectId, int] = defaultdict(int)
    filtered: Dict[str, List[Dict[str, Any]]] = {}

    for category, events in events_by_category.items():
        filtered_events: List[Dict[str, Any]] = []
        for event in events:
            company_id = event.get("company_id")
            if company_id is None:
                filtered_events.append(event)
                continue

            if company_counts[company_id] < max_per_company:
                filtered_events.append(event)
                company_counts[company_id] += 1
        filtered[category] = filtered_events

    return filtered


def _get_event_activity(company_id: str | ObjectId) -> Dict[str, int]:
    """Collect event counts and derived velocities."""
    counts_30 = get_event_count(company_id, days=30)
    counts_90 = get_event_count(company_id, days=90)
    counts_365 = get_event_count(company_id, days=365)

    return {
        "events_30d": counts_30,
        "events_90d": counts_90,
        "events_365d": counts_365,
        "velocity_30d": counts_30 * 12,
        "velocity_90d": counts_90 * 4,
        "velocity_365d": counts_365,
    }


def add_company(name: str, metadata: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """Insert a company document, returning the stored record."""
    companies = _get_collection("companies")
    payload: Dict[str, Any] = {
        "name": name,
        "description": None,  # Will be populated from seed data
        "website": None,  # Will be populated from seed data
        "added_date": datetime.utcnow(),
        "last_checked": None,
        "last_researched_date": None,
        "metadata": metadata or {},
    }

    try:
        result = companies.insert_one(payload)
        payload["_id"] = result.inserted_id
        return _serialize_document(payload)
    except DuplicateKeyError:
        existing = companies.find_one({"name": name})
        if existing is None:  # pragma: no cover - defensive branch
            raise DatabaseOperationError("Failed to insert or retrieve company.")
        return _serialize_document(existing)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to add company.") from exc


def get_all_companies() -> List[Dict[str, Any]]:
    """Return all companies sorted by name."""
    companies = _get_collection("companies")
    try:
        cursor = companies.find().sort("name", ASCENDING)
        return [_serialize_document(doc) for doc in cursor]
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch companies.") from exc


def save_article(article_data: Dict[str, Any]) -> Dict[str, Any]:
    """Persist an article document and return the stored record."""
    if "company_id" not in article_data:
        raise DatabaseOperationError("Article data must include 'company_id'.")

    article_payload = deepcopy(article_data)
    article_payload["company_id"] = _ensure_object_id(
        article_payload["company_id"], "company_id"
    )

    if "run_id" in article_payload and article_payload["run_id"] is not None:
        article_payload["run_id"] = _ensure_object_id(
            article_payload["run_id"], "run_id"
        )

    article_payload.setdefault("fetched_date", datetime.utcnow())

    articles = _get_collection("news_articles")

    try:
        result = articles.insert_one(article_payload)
        article_payload["_id"] = result.inserted_id
        return _serialize_document(article_payload)
    except DuplicateKeyError:
        existing = articles.find_one({"url": article_payload.get("url")})
        if existing is None:  # pragma: no cover - defensive branch
            raise DatabaseOperationError("Failed to insert or retrieve article.")
        return _serialize_document(existing)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to save article.") from exc


def create_run_log(initial_data: Dict[str, Any] | None = None) -> str:
    """Create a run log entry and return its identifier."""
    run_logs = _get_collection("run_logs")
    payload: Dict[str, Any] = {
        "run_date": datetime.utcnow(),
        "end_date": None,
        "companies_checked": 0,
        "articles_found": 0,
        "articles_relevant": 0,
        "status": "running",
        "errors": [],
        "summary": "",
    }
    if initial_data:
        payload.update(initial_data)

    try:
        result = run_logs.insert_one(payload)
        return str(result.inserted_id)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to create run log.") from exc


def get_latest_run_log() -> Dict[str, Any] | None:
    """Return the most recent run log document, if any."""
    run_logs = _get_collection("run_logs")
    try:
        latest = run_logs.find_one(sort=[("run_date", DESCENDING)])
        return _serialize_document(latest) if latest else None
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch latest run log.") from exc


def update_run_log(run_id: str | ObjectId, updates: Dict[str, Any]) -> Dict[str, Any]:
    """Update a run log document, returning the updated record."""
    run_logs = _get_collection("run_logs")
    object_id = _ensure_object_id(run_id, "run_id")

    safe_updates = deepcopy(updates)

    try:
        updated = run_logs.find_one_and_update(
            {"_id": object_id},
            {"$set": safe_updates},
            return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            raise DatabaseOperationError(f"Run log '{run_id}' not found.")
        return _serialize_document(updated)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to update run log.") from exc


def get_recent_articles(company_name: str, days: int) -> List[Dict[str, Any]]:
    """Fetch recent articles for a company within the given number of days."""
    if days <= 0:
        raise DatabaseOperationError("'days' must be a positive integer.")

    collections = get_collections()
    companies = collections["companies"]
    articles = collections["news_articles"]

    try:
        company = companies.find_one({"name": company_name})
        if not company:
            return []

        cutoff = datetime.utcnow() - timedelta(days=days)

        cursor = (
            articles.find(
                {
                    "company_id": company["_id"],
                    "published_date": {"$gte": cutoff},
                }
            )
            .sort("published_date", DESCENDING)
        )

        return [_serialize_document(doc) for doc in cursor]
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch recent articles.") from exc


def get_recent_articles_for_context(company_id: str | ObjectId, since_date: datetime) -> List[Dict[str, Any]]:
    """Fetch recent articles for OpenAI context, summarized for efficiency."""
    articles = _get_collection("news_articles")
    object_id = _ensure_object_id(company_id, "company_id")

    try:
        cursor = articles.find({
            "company_id": object_id,
            "published_date": {"$gte": since_date}
        }).sort("published_date", DESCENDING).limit(20)  # Limit to prevent token overflow
        
        articles_list = []
        for article in cursor:
            # Return only essential fields for context
            articles_list.append({
                "title": article.get("title", ""),
                "published_date": article.get("published_date"),
                "event_type": article.get("event_type", "other"),
                "amount_cad": article.get("amount_cad"),
                "summary": article.get("content", "")[:200] + "..." if len(article.get("content", "")) > 200 else article.get("content", ""),
                "significance_score": article.get("significance_score", 0),
                "source": article.get("source", "")
            })
        
        return articles_list
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch articles for context.") from exc


def update_company_last_researched_date(company_id: str | ObjectId) -> None:
    """Update company's last researched date to now."""
    companies = _get_collection("companies")
    object_id = _ensure_object_id(company_id, "company_id")
    
    try:
        companies.update_one(
            {"_id": object_id},
            {"$set": {"last_researched_date": _utc_now()}}
        )
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to update last researched date.") from exc


def update_company_description(company_id: str | ObjectId, description: str) -> None:
    """Update company's description."""
    companies = _get_collection("companies")
    object_id = _ensure_object_id(company_id, "company_id")
    
    try:
        companies.update_one(
            {"_id": object_id},
            {"$set": {"description": description}}
        )
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to update company description.") from exc


def update_company_website(company_id: str | ObjectId, website: str) -> None:
    """Update company's website."""
    companies = _get_collection("companies")
    object_id = _ensure_object_id(company_id, "company_id")
    
    try:
        companies.update_one(
            {"_id": object_id},
            {"$set": {"website": website}}
        )
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to update company website.") from exc


def update_company_info(company_id: str | ObjectId, description: str = None, website: str = None) -> None:
    """Update company's description and/or website."""
    companies = _get_collection("companies")
    object_id = _ensure_object_id(company_id, "company_id")
    
    update_fields = {}
    if description is not None:
        update_fields["description"] = description
    if website is not None:
        update_fields["website"] = website
    
    if not update_fields:
        return
    
    try:
        companies.update_one(
            {"_id": object_id},
            {"$set": update_fields}
        )
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to update company info.") from exc


def migrate_research_summaries_to_descriptions() -> int:
    """Migrate existing research_summary data to description field."""
    companies = _get_collection("companies")
    
    try:
        # Find companies that have research_summary but no description
        cursor = companies.find({
            "research_data.research_summary": {"$exists": True},
            "$or": [
                {"description": {"$exists": False}},
                {"description": None}
            ]
        })
        
        updated_count = 0
        for company in cursor:
            research_summary = company.get("research_data", {}).get("research_summary")
            if research_summary:
                companies.update_one(
                    {"_id": company["_id"]},
                    {"$set": {"description": research_summary}}
                )
                updated_count += 1
        
        return updated_count
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to migrate research summaries.") from exc


def generate_report(run_id: str | ObjectId) -> Dict[str, Any]:
    """Generate a summary report for a completed run."""
    run_logs = _get_collection("run_logs")
    articles = _get_collection("news_articles")
    object_id = _ensure_object_id(run_id, "run_id")

    try:
        run_log = run_logs.find_one({"_id": object_id})
        if not run_log:
            raise DatabaseOperationError(f"Run log '{run_id}' not found.")

        pipeline = [
            {"$match": {"run_id": object_id}},
            {
                "$group": {
                    "_id": None,
                    "articles_found": {"$sum": 1},
                    "articles_relevant": {
                        "$sum": {
                            "$cond": [
                                {"$gte": ["$relevance_score", 6]},
                                1,
                                0,
                            ]
                        }
                    },
                    "sources": {"$addToSet": "$source"},
                }
            },
        ]

        stats = next(articles.aggregate(pipeline), None)
        aggregated = {
            "articles_found": stats["articles_found"],
            "articles_relevant": stats["articles_relevant"],
            "sources": sorted(filter(None, stats.get("sources", []))),
        } if stats else {
            "articles_found": 0,
            "articles_relevant": 0,
            "sources": [],
        }

        report = {
            "run_id": str(object_id),
            "run_date": run_log.get("run_date"),
            "end_date": run_log.get("end_date"),
            "status": run_log.get("status"),
            "companies_checked": run_log.get("companies_checked", 0),
            "articles_found": aggregated["articles_found"],
            "articles_relevant": aggregated["articles_relevant"],
            "sources": aggregated["sources"],
            "errors": run_log.get("errors", []),
            "summary": run_log.get("summary", ""),
        }
        return report
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to generate report.") from exc


def calculate_event_significance(event: Dict[str, Any]) -> int:
    """Calculate how significant an individual event is (0-100)."""
    base_scores: Dict[str, Any] = {
        "funding": {
            "seed": 40,
            "series a": 60,
            "series b": 75,
            "series c": 85,
            "series c+": 85,
            "series d": 90,
            "growth": 90,
        },
        "exit": 95,
        "partnership": 50,
        "government": 55,
        "product": 45,
        "regulatory": 60,
    }

    event_type = (event.get("event_type") or "").lower()
    score = 50

    if event_type == "funding":
        round_name = (
            str(event.get("details", {}).get("round") or event.get("stage") or "")
        ).strip()
        normalized_round = round_name.lower()
        funding_base = base_scores["funding"]
        score = funding_base.get(normalized_round, 55)

        amount_value = _to_number(
            event.get("amount_usd")
            or event.get("details", {}).get("amount_usd")
            or event.get("details", {}).get("amount")
        )
        if amount_value >= 50_000_000:
            score += 15
        elif amount_value >= 20_000_000:
            score += 10
        elif amount_value >= 10_000_000:
            score += 5
    else:
        base_value = base_scores.get(event_type)
        if isinstance(base_value, int):
            score = base_value

    if event_type == "partnership":
        partners = (
            event.get("details", {}).get("partners")
            or event.get("details", {}).get("partner_names")
            or event.get("partners")
            or []
        )
        if isinstance(partners, str):
            partners = [partners]

        if any(is_major_company(str(partner)) for partner in partners):
            score += 20

    if event_type == "government":
        amount_value = _to_number(
            event.get("amount_usd") or event.get("details", {}).get("amount_usd")
        )
        if amount_value >= 10_000_000:
            score += 25
        elif amount_value >= 1_000_000:
            score += 15

    if event_type == "exit":
        valuation_value = _to_number(
            event.get("details", {}).get("valuation_usd") or event.get("valuation_usd")
        )
        if valuation_value >= 100_000_000:
            score = 100
        elif valuation_value >= 50_000_000:
            score = max(score, 95)

    return int(max(0, min(score, 100)))


def calculate_company_momentum(company_id: str | ObjectId) -> int:
    """Calculate company momentum based on velocity, acceleration, and quality."""
    activity = _get_event_activity(company_id)

    velocity_30d = activity["velocity_30d"]
    velocity_90d = activity["velocity_90d"]
    velocity_365d = activity["velocity_365d"]

    if velocity_30d > velocity_90d > velocity_365d:
        acceleration_bonus = 20
    elif velocity_30d > velocity_365d:
        acceleration_bonus = 10
    else:
        acceleration_bonus = 0

    base_momentum = min(velocity_30d * 5, 60)

    recent_events = get_recent_events(company_id, days=90)
    significance_scores: List[float] = []
    for event in recent_events:
        score = event.get("scores", {}).get("significance_score")
        if score is None:
            score = calculate_event_significance(event)
        significance_scores.append(float(score))

    avg_significance = (
        sum(significance_scores) / len(significance_scores)
        if significance_scores
        else 0.0
    )
    quality_bonus = (avg_significance / 100.0) * 20

    momentum = base_momentum + acceleration_bonus + quality_bonus
    return int(round(min(momentum, 100)))


def _determine_growth_trajectory(activity: Dict[str, int]) -> str:
    """Infer growth trajectory from event velocities."""
    velocity_30d = activity["velocity_30d"]
    velocity_90d = activity["velocity_90d"]
    velocity_365d = activity["velocity_365d"]

    if velocity_30d > velocity_90d > velocity_365d:
        return "accelerating"

    if velocity_30d < velocity_90d < velocity_365d and velocity_365d > 0:
        return "declining"

    if velocity_30d >= velocity_365d * 1.2 and velocity_30d >= velocity_90d:
        return "accelerating"

    if velocity_365d >= 1 and velocity_30d <= velocity_365d * 0.5:
        return "declining"

    return "steady"


def calculate_company_impact(company: Dict[str, Any]) -> int:
    """Calculate the overall market impact score for a company."""
    metadata = company.get("metadata", {})
    score = 50.0

    total_funding = _to_number(metadata.get("total_funding_usd"))
    if total_funding >= 100_000_000:
        score += 25
    elif total_funding >= 50_000_000:
        score += 20
    elif total_funding >= 20_000_000:
        score += 15
    elif total_funding >= 10_000_000:
        score += 10

    stage = (company.get("stage") or "").strip()
    stage_bonus = {
        "seed": 0,
        "series a": 5,
        "series b": 10,
        "series c": 15,
        "series c+": 20,
        "growth": 20,
    }
    score += stage_bonus.get(stage.lower(), 0)

    partnership_events = get_events_by_type(company["_id"], "partnership", since_days=365)
    if len(partnership_events) >= 5:
        score += 10

    government_events = get_events_by_type(company["_id"], "government", since_days=365)
    if government_events:
        score += 15

    employee_range = metadata.get("employee_range")
    employee_count = parse_employee_count(employee_range)
    if employee_count >= 500:
        score += 10
    elif employee_count >= 100:
        score += 5

    return int(max(0, min(score, 100)))


def classify_market_position(company: Dict[str, Any]) -> str:
    """Classify a company into a market position bucket."""
    metadata = company.get("metadata", {})
    total_funding = _to_number(metadata.get("total_funding_usd"))
    stage = (company.get("stage") or "").strip()
    employee_count = parse_employee_count(metadata.get("employee_range"))
    momentum_score = (
        company.get("scores", {}).get("momentum_score")
        if isinstance(company.get("scores"), dict)
        else 0
    ) or 0

    funding_score = 0
    if total_funding >= 100_000_000:
        funding_score = 3
    elif total_funding >= 20_000_000:
        funding_score = 2
    elif total_funding >= 5_000_000:
        funding_score = 1

    stage_score = 0
    stage_lower = stage.lower()
    if stage_lower in {"series c", "series c+", "growth"}:
        stage_score = 3
    elif stage_lower in {"series b"}:
        stage_score = 2
    elif stage_lower in {"series a"}:
        stage_score = 1

    employee_score = 0
    if employee_count >= 500:
        employee_score = 3
    elif employee_count >= 100:
        employee_score = 2
    elif employee_count >= 50:
        employee_score = 1

    total_score = funding_score + stage_score + employee_score

    if total_score >= 7:
        return "enterprise-leader"
    if total_score >= 4:
        return "mid-market-mover" if momentum_score >= 70 else "mid-market-steady"
    return "startup-rocket" if momentum_score >= 80 else "startup-early"


def update_company_scores(company_id: str | ObjectId) -> Dict[str, Any]:
    """Recalculate company scores and persist them."""
    company = _ensure_company_document(company_id)
    activity = _get_event_activity(company["_id"])

    momentum_score = calculate_company_momentum(company["_id"])
    impact_score = calculate_company_impact(company)

    enriched_company = deepcopy(company)
    scores_dict = enriched_company.setdefault("scores", {})
    scores_dict["momentum_score"] = momentum_score

    market_position = classify_market_position(enriched_company)
    growth_trajectory = _determine_growth_trajectory(activity)

    scores_payload = {
        "momentum_score": momentum_score,
        "impact_score": impact_score,
        "growth_trajectory": growth_trajectory,
        "market_position": market_position,
        "last_calculated": _utc_now(),
    }

    companies = _get_collection("companies")
    try:
        updated = companies.find_one_and_update(
            {"_id": company["_id"]},
            {
                "$set": {
                    "scores": scores_payload,
                    "updated_at": _utc_now(),
                }
            },
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to update company scores.") from exc

    if updated is None:
        raise DatabaseOperationError("Unable to refresh company scores.")

    return _serialize_document(updated)


def select_onepager_events(
    start_date: datetime,
    end_date: datetime,
    *,
    max_per_category: int = 5,
) -> Dict[str, List[Dict[str, Any]]]:
    """Select top events for a one-pager between two dates."""
    events = get_events_by_daterange(start_date, end_date)
    if not events:
        return {}

    for event in events:
        scores = event.setdefault("scores", {})
        significance = scores.get("significance_score")
        if significance is None:
            significance = calculate_event_significance(event)
            scores["significance_score"] = significance

        relevance = scores.get("relevance_score", 0)
        if relevance is None:
            relevance = 0

        recency_weight = _calculate_recency_weight(event.get("event_date"))
        scores["recency_weight"] = recency_weight

        final_score = ((significance * 0.6) + (float(relevance) * 10 * 0.4)) * recency_weight
        scores["final_score"] = final_score

    by_category: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for event in events:
        by_category[event.get("event_type", "other")].append(event)

    selected: Dict[str, List[Dict[str, Any]]] = {}

    funding_events = sorted(
        by_category.get("funding", []),
        key=lambda e: (
            _to_number(e.get("amount_cad") or e.get("amount_usd") or e.get("details", {}).get("amount_usd")),
            e.get("scores", {}).get("final_score", 0),
        ),
        reverse=True,
    )[:max_per_category]
    selected["funding"] = funding_events

    partnerships = sorted(
        by_category.get("partnership", []),
        key=lambda e: e.get("scores", {}).get("final_score", 0),
        reverse=True,
    )[:max_per_category]
    selected["partnerships"] = partnerships

    selected["exits"] = by_category.get("exit", [])
    selected["government"] = by_category.get("government", [])

    selected = apply_company_diversity(selected, max_per_company=2)

    # Add article extracts for better LLM context
    result = {}
    for category, events_list in selected.items():
        if not events_list:
            continue

        enhanced_events = []
        for event in events_list:
            serialized_event = _serialize_document(event)

            # Add article extract: prefer summary, fallback to truncated content
            summary = event.get("summary", "")
            content = event.get("content", "")

            if summary:
                serialized_event["article_extract"] = summary[:500]
            elif content:
                serialized_event["article_extract"] = content[:500] + ("..." if len(content) > 500 else "")
            else:
                serialized_event["article_extract"] = ""

            enhanced_events.append(serialized_event)

        result[category] = enhanced_events

    return result


def find_mid_market_movers(
    days: int = 90, min_momentum: int = 70
) -> List[Dict[str, Any]]:
    """Find mid-market companies with strong recent momentum."""
    companies = _get_collection("companies")

    try:
        cursor = companies.find(
            {
                "scores.market_position": {"$regex": "mid-market"},
                "scores.momentum_score": {"$gte": min_momentum},
                "event_summary.last_90_days": {"$gte": 3},
            }
        ).sort("scores.momentum_score", DESCENDING)
        candidates = list(cursor)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to query mid-market movers.") from exc

    results: List[Dict[str, Any]] = []
    for company in candidates:
        recent_events = get_recent_events(company["_id"], days=days)
        trajectory = analyze_company_trajectory(company["_id"], months=max(days // 30, 3))

        results.append(
            {
                "company_id": str(company["_id"]),
                "company": company.get("name"),
                "momentum_score": company.get("scores", {}).get("momentum_score"),
                "trajectory": trajectory,
                "key_events": [
                    _serialize_document(event) for event in recent_events[:3]
                ],
                "funding_velocity": calculate_funding_velocity(company["_id"]),
            }
        )

    return results


def analyze_company_trajectory(
    company_id: str | ObjectId, months: int = 12
) -> Dict[str, Any]:
    """Analyze company trajectory using historical snapshots."""
    snapshots_collection = _get_collection("company_snapshots")
    object_id = _ensure_object_id(company_id, "company_id")
    start_date = _utc_now() - timedelta(days=months * 30)

    try:
        cursor = snapshots_collection.find(
            {
                "company_id": object_id,
                "snapshot_date": {"$gte": start_date},
            }
        ).sort("snapshot_date", ASCENDING)
        snapshots = list(cursor)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to analyze company trajectory.") from exc

    trajectory: Dict[str, Any] = {
        "funding_growth": [],
        "momentum_trend": [],
        "employee_growth": [],
        "event_velocity": [],
        "inflection_points": [],
    }

    prev_snapshot: Optional[Dict[str, Any]] = None
    momentum_scores: List[float] = []

    for snapshot in snapshots:
        snapshot_date = _normalize_datetime(snapshot.get("snapshot_date"))
        if snapshot_date is None:
            continue

        momentum_score = snapshot.get("momentum_score")
        if momentum_score is not None:
            momentum_scores.append(float(momentum_score))

        if prev_snapshot:
            funding_change = (
                _to_number(snapshot.get("total_funding_usd"))
                - _to_number(prev_snapshot.get("total_funding_usd"))
            )
            if funding_change > 0:
                trajectory["funding_growth"].append(
                    {
                        "date": snapshot_date,
                        "amount": funding_change,
                    }
                )

            momentum_delta = (
                _to_number(snapshot.get("momentum_score"))
                - _to_number(prev_snapshot.get("momentum_score"))
            )
            trajectory["momentum_trend"].append(
                {
                    "date": snapshot_date,
                    "score": snapshot.get("momentum_score"),
                    "delta": momentum_delta,
                }
            )

            if momentum_delta >= 20:
                trajectory["inflection_points"].append(
                    {
                        "date": snapshot_date,
                        "type": "momentum_surge",
                        "magnitude": momentum_delta,
                    }
                )

            employee_delta = (
                _to_number(snapshot.get("employee_count"))
                - _to_number(prev_snapshot.get("employee_count"))
            )
            if employee_delta:
                trajectory["employee_growth"].append(
                    {
                        "date": snapshot_date,
                        "delta": employee_delta,
                        "current": snapshot.get("employee_count"),
                    }
                )
        else:
            trajectory["momentum_trend"].append(
                {
                    "date": snapshot_date,
                    "score": snapshot.get("momentum_score"),
                    "delta": None,
                }
            )

        trajectory["event_velocity"].append(
            {
                "date": snapshot_date,
                "monthly_event_velocity": snapshot.get("monthly_event_velocity"),
            }
        )

        prev_snapshot = snapshot

    if len(momentum_scores) >= 3:
        recent_avg = sum(momentum_scores[-3:]) / 3
        early_avg = sum(momentum_scores[:3]) / 3

        if recent_avg > early_avg + 15:
            trajectory["classification"] = "accelerating"
        elif recent_avg < early_avg - 15:
            trajectory["classification"] = "declining"
        else:
            trajectory["classification"] = "steady"
    elif momentum_scores:
        trajectory["classification"] = "steady"
    else:
        trajectory["classification"] = "insufficient-data"

    return trajectory


def find_large_movers(
    timeframe_days: int = 180, threshold: str = "top_10_percent"
) -> List[Dict[str, Any]]:
    """Identify breakout companies over the given timeframe."""
    companies_collection = _get_collection("companies")

    try:
        all_companies = list(companies_collection.find())
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch companies.") from exc

    for company in all_companies:
        recent_events = get_recent_events(company["_id"], days=timeframe_days)

        total_impact = 0.0
        for event in recent_events:
            significance = event.get("scores", {}).get("significance_score")
            if significance is None:
                significance = calculate_event_significance(event)
            total_impact += float(significance) * _calculate_recency_weight(
                event.get("event_date")
            )

        funding_events = [event for event in recent_events if event.get("event_type") == "funding"]
        funding_sum = sum(_to_number(event.get("amount_usd")) for event in funding_events)

        partnership_events = [
            event for event in recent_events if event.get("event_type") == "partnership"
        ]
        high_value_partnerships = 0
        for event in partnership_events:
            significance = event.get("scores", {}).get("significance_score")
            if significance is None:
                significance = calculate_event_significance(event)
            if significance >= 70:
                high_value_partnerships += 1

        movement_score = (
            total_impact * 0.5
            + (funding_sum / 1_000_000) * 0.3
            + high_value_partnerships * 10 * 0.2
        )
        company["movement_score"] = movement_score

    sorted_companies = sorted(
        all_companies, key=lambda c: c.get("movement_score", 0), reverse=True
    )

    if threshold == "top_10_percent":
        cutoff = max(int(len(sorted_companies) * 0.1), 1) if sorted_companies else 0
        selected = sorted_companies[:cutoff]
    elif threshold == "score_above_100":
        selected = [c for c in sorted_companies if c.get("movement_score", 0) >= 100]
    else:
        selected = sorted_companies[:20]

    return [
        {
            **_serialize_document(company),
            "movement_score": round(company.get("movement_score", 0), 2),
        }
        for company in selected
    ]


def analyze_sector_trends(industry: str, months: int = 6) -> Dict[str, Any]:
    """Analyze macro trends for a given industry."""
    companies_collection = _get_collection("companies")

    try:
        companies_cursor = companies_collection.find({"industry": industry})
        companies = list(companies_cursor)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch companies for industry.") from exc

    if not companies:
        return {
            "total_funding": 0,
            "avg_round_size": 0,
            "funding_events": 0,
            "partnership_velocity": 0,
            "government_engagement": 0,
            "top_investors": [],
            "emerging_themes": [],
            "hot_companies": [],
        }

    company_ids = [company["_id"] for company in companies]
    events_collection = _get_collection("news_articles")
    start_date = _utc_now() - timedelta(days=months * 30)

    try:
        events_cursor = events_collection.find(
            {
                "company_id": {"$in": company_ids},
                "event_date": {"$gte": start_date},
            }
        )
        events = list(events_cursor)
    except PyMongoError as exc:
        raise DatabaseOperationError("Failed to fetch sector events.") from exc

    analysis = {
        "total_funding": 0.0,
        "avg_round_size": 0.0,
        "funding_events": 0,
        "partnership_velocity": 0,
        "government_engagement": 0,
        "top_investors": Counter(),
        "emerging_themes": Counter(),
        "hot_companies": [],
    }

    for event in events:
        event_type = event.get("event_type")
        if event_type == "funding":
            amount = _to_number(event.get("amount_usd"))
            analysis["total_funding"] += amount
            analysis["funding_events"] += 1

            investors = event.get("details", {}).get("investors") or []
            if isinstance(investors, str):
                investors = [investors]
            analysis["top_investors"].update(map(str, investors))

        elif event_type == "partnership":
            analysis["partnership_velocity"] += 1
        elif event_type == "government":
            analysis["government_engagement"] += 1

        tags = event.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        analysis["emerging_themes"].update(map(str, tags))

    if analysis["funding_events"]:
        analysis["avg_round_size"] = (
            analysis["total_funding"] / analysis["funding_events"]
        )

    hot_companies: List[Dict[str, Any]] = []
    for company in companies:
        scores = company.get("scores", {}) or {}
        momentum = scores.get("momentum_score") or 0
        if momentum >= 70:
            hot_companies.append(
                {
                    "company_id": str(company["_id"]),
                    "name": company.get("name"),
                    "momentum": momentum,
                    "recent_event_count": get_event_count(company["_id"], days=90),
                }
            )

    hot_companies.sort(key=lambda entry: entry["momentum"], reverse=True)

    return {
        "total_funding": analysis["total_funding"],
        "avg_round_size": analysis["avg_round_size"],
        "funding_events": analysis["funding_events"],
        "partnership_velocity": analysis["partnership_velocity"],
        "government_engagement": analysis["government_engagement"],
        "top_investors": [
            {"investor": investor, "count": count}
            for investor, count in analysis["top_investors"].most_common(10)
        ],
        "emerging_themes": [
            {"theme": theme, "count": count}
            for theme, count in analysis["emerging_themes"].most_common(10)
        ],
        "hot_companies": hot_companies,
    }
