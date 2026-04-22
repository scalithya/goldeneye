"""Utility script to recalculate company and event scores."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, Tuple

from pymongo.errors import PyMongoError

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from database import operations  # noqa: E402  # pylint: disable=wrong-import-position
from database.schema import get_database  # noqa: E402  # pylint: disable=wrong-import-position


def _utc_now():
    """Return a naive UTC datetime."""
    return operations._utc_now()  # type: ignore[attr-defined]


def _normalize_datetime(value):
    """Normalize datetimes to naive UTC for calculations."""
    return operations._normalize_datetime(value)  # type: ignore[attr-defined]


def _calculate_recency_weight(event_date):
    """Recency decay helper consistent with operations module."""
    return operations._calculate_recency_weight(event_date)  # type: ignore[attr-defined]


def _summarize_event_update(result) -> Tuple[int, int]:
    """Return matched and modified counts from an update result."""
    matched = getattr(result, "matched_count", 0)
    modified = getattr(result, "modified_count", 0)
    return matched, modified


def score_all_events() -> Dict[str, int]:
    """Recalculate significance and recency weights for all events."""
    db = get_database()
    events = db["news_events"]
    processed = modified = 0

    try:
        cursor = events.find()
    except PyMongoError as exc:
        raise RuntimeError("Failed to iterate news events.") from exc

    for event in cursor:
        processed += 1
        significance = operations.calculate_event_significance(event)
        recency_weight = _calculate_recency_weight(event.get("event_date"))

        scores = event.get("scores") or {}
        relevance = scores.get("relevance_score", 0) or 0
        final_score = ((significance * 0.6) + (float(relevance) * 10 * 0.4)) * recency_weight

        update_payload = {
            "scores.significance_score": int(significance),
            "scores.recency_weight": recency_weight,
            "scores.final_score": final_score,
        }

        try:
            result = events.update_one({"_id": event["_id"]}, {"$set": update_payload})
        except PyMongoError as exc:  # pragma: no cover - defensive
            raise RuntimeError("Failed to update event scores.") from exc

        _, modified_count = _summarize_event_update(result)
        modified += modified_count

    return {"processed": processed, "updated": modified}


def score_all_companies() -> Dict[str, int]:
    """Recalculate company-level scores for every company."""
    db = get_database()
    companies = db["companies"]
    processed = updated = 0

    try:
        cursor = companies.find({}, {"_id": 1})
    except PyMongoError as exc:
        raise RuntimeError("Failed to iterate companies.") from exc

    for company in cursor:
        processed += 1
        company_id = company["_id"]
        result = operations.update_company_scores(company_id)
        if result:
            updated += 1

    return {"processed": processed, "updated": updated}


def _snapshot_payload(company: Dict[str, object]) -> Dict[str, object]:
    """Build snapshot document for a company."""
    metadata = company.get("metadata") or {}
    scores = company.get("scores") or {}
    now = _utc_now()

    events_30 = operations.get_event_count(company["_id"], days=30)
    events_90 = operations.get_event_count(company["_id"], days=90)

    employee_count = metadata.get("employee_count")
    if employee_count is None:
        employee_count = operations.parse_employee_count(metadata.get("employee_range"))  # type: ignore[arg-type]

    snapshot = {
        "company_id": company["_id"],
        "snapshot_date": now,
        "stage": company.get("stage"),
        "total_funding_usd": metadata.get("total_funding_usd"),
        "employee_count": employee_count,
        "momentum_score": scores.get("momentum_score"),
        "impact_score": scores.get("impact_score"),
        "market_position": scores.get("market_position"),
        "event_count_30d": events_30,
        "monthly_event_velocity": events_90 / 3 if events_90 else 0,
    }

    return snapshot


def create_company_snapshots() -> Dict[str, int]:
    """Create snapshot entries for all companies."""
    db = get_database()
    companies = db["companies"]
    snapshots = db["company_snapshots"]

    created = 0
    try:
        cursor = companies.find()
    except PyMongoError as exc:
        raise RuntimeError("Failed to iterate companies.") from exc

    for company in cursor:
        payload = _snapshot_payload(company)

        try:
            snapshots.insert_one(payload)
        except PyMongoError as exc:  # pragma: no cover - defensive
            raise RuntimeError("Failed to insert company snapshot.") from exc

        created += 1

    return {"created": created}


def parse_args():
    """Configure CLI arguments."""
    parser = argparse.ArgumentParser(description="Recalculate company and event scores.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="Recalculate events, companies, and snapshots.")
    group.add_argument("--events", action="store_true", help="Recalculate event-level scores.")
    group.add_argument("--companies", action="store_true", help="Recalculate company-level scores.")
    group.add_argument(
        "--snapshots",
        action="store_true",
        help="Create company snapshots with current metrics.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    reports = []

    if args.all or args.events:
        report = score_all_events()
        reports.append(("events", report))

    if args.all or args.companies:
        report = score_all_companies()
        reports.append(("companies", report))

    if args.all or args.snapshots:
        report = create_company_snapshots()
        reports.append(("snapshots", report))

    for label, report in reports:
        print(f"{label}: {report}")


if __name__ == "__main__":
    main()
