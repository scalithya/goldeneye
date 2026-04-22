"""Flask server exposing endpoints for the Company News Monitor."""

from __future__ import annotations

import logging
from datetime import datetime
from http import HTTPStatus
from typing import Any, Dict, List

from flask import Flask, jsonify, request
from flask_cors import CORS

from database import operations
from database.schema import initialize_indexes

logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)


def _parse_json_payload() -> Dict[str, Any]:
    """Return the request JSON payload or an empty dict."""
    if not request.is_json:
        raise ValueError("Expected JSON payload.")
    payload = request.get_json(silent=True)
    if payload is None:
        raise ValueError("Malformed JSON payload.")
    return payload


def _parse_datetime(value: str, field: str) -> datetime:
    """Parse an ISO8601 datetime string."""
    try:
        normalized = value.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized)
    except Exception as exc:
        raise ValueError(f"Invalid datetime for '{field}'.") from exc


def _to_jsonable(value: Any) -> Any:
    """Recursively convert datetimes into ISO formatted strings."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, list):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_jsonable(item) for key, item in value.items()}
    return value


@app.before_request
def log_request() -> None:  # pragma: no cover - logging side effect
    payload = request.get_json(silent=True)
    logger.info("Incoming %s %s payload=%s", request.method, request.path, payload)


@app.post("/get_tracked_companies")
def get_tracked_companies():
    """Return all tracked companies."""
    try:
        companies = operations.get_all_companies()
        result = [
            {"id": company.get("_id"), "name": company.get("name")}
            for company in companies
        ]
        return jsonify({"companies": result}), HTTPStatus.OK
    except operations.DatabaseOperationError as exc:
        logger.exception("Failed to retrieve companies.")
        return (
            jsonify({"error": "Failed to retrieve companies.", "details": str(exc)}),
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )


@app.post("/save_article")
def save_article():
    """Persist a news article."""
    try:
        payload = _parse_json_payload()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), HTTPStatus.BAD_REQUEST

    required_fields = [
        "company_id",
        "title",
        "url",
        "source",
        "published_date",
        "summary",
        "relevance_score",
        "sentiment",
        "reasoning",
    ]

    missing = [field for field in required_fields if field not in payload]
    if missing:
        return (
            jsonify({"error": f"Missing required fields: {', '.join(missing)}."}),
            HTTPStatus.BAD_REQUEST,
        )

    try:
        published_date = _parse_datetime(payload["published_date"], "published_date")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), HTTPStatus.BAD_REQUEST

    try:
        relevance_score = float(payload["relevance_score"])
    except (TypeError, ValueError):
        return jsonify({"error": "Field 'relevance_score' must be numeric."}), HTTPStatus.BAD_REQUEST

    article_data: Dict[str, Any] = {
        "company_id": payload["company_id"],
        "company_name": payload.get("company_name"),
        "title": payload["title"],
        "url": payload["url"],
        "source": payload["source"],
        "published_date": published_date,
        "summary": payload["summary"],
        "relevance_score": relevance_score,
        "sentiment": payload["sentiment"],
        "reasoning": payload["reasoning"],
        "run_id": payload.get("run_id"),
    }

    try:
        operations.save_article(article_data)
        return (
            jsonify({"success": True, "message": "Article saved."}),
            HTTPStatus.OK,
        )
    except operations.DatabaseOperationError as exc:
        logger.exception("Failed to save article.")
        return (
            jsonify({"success": False, "message": str(exc)}),
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )


@app.post("/create_run_log")
def create_run_log():
    """Create a new run log."""
    try:
        run_id = operations.create_run_log()
        return jsonify({"run_id": run_id}), HTTPStatus.CREATED
    except operations.DatabaseOperationError as exc:
        logger.exception("Failed to create run log.")
        return (
            jsonify({"error": "Failed to create run log.", "details": str(exc)}),
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )


@app.post("/update_run_log")
def update_run_log():
    """Update a run log document."""
    try:
        payload = _parse_json_payload()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), HTTPStatus.BAD_REQUEST

    if "run_id" not in payload:
        return jsonify({"error": "Missing required field: run_id."}), HTTPStatus.BAD_REQUEST

    updates = payload.get("updates")
    if not isinstance(updates, dict):
        return jsonify({"error": "Field 'updates' must be a JSON object."}), HTTPStatus.BAD_REQUEST

    try:
        operations.update_run_log(payload["run_id"], updates)
        return jsonify({"success": True}), HTTPStatus.OK
    except operations.DatabaseOperationError as exc:
        logger.exception("Failed to update run log.")
        return (
            jsonify({"success": False, "error": str(exc)}),
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )


@app.post("/get_recent_articles")
def get_recent_articles():
    """Retrieve recent articles for a company."""
    try:
        payload = _parse_json_payload()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), HTTPStatus.BAD_REQUEST

    company_name = payload.get("company_name")
    days = payload.get("days", 30)

    try:
        days_int = int(days)
    except (TypeError, ValueError):
        return jsonify({"error": "Field 'days' must be an integer."}), HTTPStatus.BAD_REQUEST

    try:
        if company_name:
            articles = operations.get_recent_articles(company_name, days_int)
        else:
            companies = operations.get_all_companies()
            articles = []
            for company in companies:
                name = company.get("name")
                if name:
                    articles.extend(operations.get_recent_articles(name, days_int))
            articles.sort(
                key=lambda article: article.get("published_date"), reverse=True
            )

        return jsonify({"articles": _to_jsonable(articles)}), HTTPStatus.OK
    except operations.DatabaseOperationError as exc:
        logger.exception("Failed to fetch recent articles.")
        return (
            jsonify({"error": "Failed to fetch recent articles.", "details": str(exc)}),
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )


@app.post("/generate_report")
def generate_report():
    """Generate a summary report."""
    try:
        payload = _parse_json_payload()
    except ValueError as exc:
        return jsonify({"error": str(exc)}), HTTPStatus.BAD_REQUEST

    run_id = payload.get("run_id")

    if not run_id:
        try:
            latest_run = operations.get_latest_run_log()
        except operations.DatabaseOperationError as exc:
            logger.exception("Failed to fetch latest run log.")
            return (
                jsonify({"error": "Failed to determine latest run.", "details": str(exc)}),
                HTTPStatus.INTERNAL_SERVER_ERROR,
            )
        if not latest_run:
            return (
                jsonify({"error": "No runs available to generate a report."}),
                HTTPStatus.NOT_FOUND,
            )
        run_id = latest_run.get("_id")

    try:
        report = operations.generate_report(run_id)
        return jsonify({"report": _to_jsonable(report)}), HTTPStatus.OK
    except operations.DatabaseOperationError as exc:
        logger.exception("Failed to generate report.")
        return (
            jsonify({"error": "Failed to generate report.", "details": str(exc)}),
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )


def create_app() -> Flask:
    """Factory used by tests to create the Flask app."""
    return app


def _bootstrap() -> None:
    """Initialize server prerequisites before serving requests."""
    try:
        initialize_indexes()
    except RuntimeError:
        # The application can continue; operations will fail fast if DB unavailable.
        logger.exception("Index initialization failed.")


if __name__ == "__main__":
    _bootstrap()
    app.run(host="127.0.0.1", port=5000, debug=False)
