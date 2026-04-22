"""Tests for the Flask server endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List
from unittest.mock import MagicMock

import pytest

from server import create_app


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch):
    app = create_app()
    app.config.update(TESTING=True)
    return app.test_client()


def test_get_tracked_companies(client, monkeypatch: pytest.MonkeyPatch):
    mock_companies = [{"_id": "c1", "name": "Acme"}, {"_id": "c2", "name": "Globex"}]
    monkeypatch.setattr("server.operations.get_all_companies", lambda: mock_companies)

    response = client.post("/get_tracked_companies", json={})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload == {
        "companies": [
            {"id": "c1", "name": "Acme"},
            {"id": "c2", "name": "Globex"},
        ]
    }


def test_save_article_success(client, monkeypatch: pytest.MonkeyPatch):
    saved_payload: Dict[str, Any] = {}

    def _fake_save(article: Dict[str, Any]):
        saved_payload.update(article)
        return {}

    monkeypatch.setattr("server.operations.save_article", _fake_save)

    data = {
        "company_id": "c1",
        "company_name": "Acme",
        "title": "News",
        "url": "https://example.com",
        "source": "Example",
        "published_date": "2024-06-01T10:00:00Z",
        "summary": "Summary text",
        "relevance_score": 8,
        "sentiment": "Positive",
        "reasoning": "Relevant content",
        "run_id": "r1",
    }

    response = client.post("/save_article", json=data)
    assert response.status_code == 200
    assert response.get_json() == {"success": True, "message": "Article saved."}
    assert saved_payload["title"] == "News"
    assert isinstance(saved_payload["published_date"], datetime)


def test_save_article_missing_fields(client):
    response = client.post("/save_article", json={"company_id": "c1"})
    assert response.status_code == 400
    assert "Missing required fields" in response.get_json()["error"]


def test_create_run_log(client, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("server.operations.create_run_log", lambda: "run_123")
    response = client.post("/create_run_log", json={})
    assert response.status_code == 201
    assert response.get_json() == {"run_id": "run_123"}


def test_update_run_log_success(client, monkeypatch: pytest.MonkeyPatch):
    update_mock = MagicMock()
    monkeypatch.setattr("server.operations.update_run_log", update_mock)

    response = client.post(
        "/update_run_log",
        json={"run_id": "r1", "updates": {"status": "completed"}},
    )
    assert response.status_code == 200
    assert response.get_json() == {"success": True}
    update_mock.assert_called_once_with("r1", {"status": "completed"})


def test_get_recent_articles_for_company(client, monkeypatch: pytest.MonkeyPatch):
    articles = [
        {"_id": "a1", "published_date": datetime(2024, 6, 1), "title": "Article"},
    ]
    monkeypatch.setattr(
        "server.operations.get_recent_articles", lambda name, days: articles
    )

    response = client.post(
        "/get_recent_articles", json={"company_name": "Acme", "days": 7}
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["articles"][0]["title"] == "Article"
    assert payload["articles"][0]["published_date"].startswith("2024-06-01")


def test_get_recent_articles_all_companies(client, monkeypatch: pytest.MonkeyPatch):
    companies = [{"_id": "c1", "name": "Acme"}, {"_id": "c2", "name": "Globex"}]

    def _recent(name: str, days: int) -> List[Dict[str, Any]]:
        return [
            {
                "_id": f"{name.lower()}_{days}",
                "title": f"{name} headline",
                "published_date": datetime(2024, 6, 1),
            }
        ]

    monkeypatch.setattr("server.operations.get_all_companies", lambda: companies)
    monkeypatch.setattr("server.operations.get_recent_articles", _recent)

    response = client.post("/get_recent_articles", json={})
    assert response.status_code == 200
    payload = response.get_json()
    assert len(payload["articles"]) == 2


def test_generate_report_with_run_id(client, monkeypatch: pytest.MonkeyPatch):
    report = {"run_id": "r1", "status": "completed", "run_date": datetime(2024, 6, 1)}
    monkeypatch.setattr("server.operations.generate_report", lambda rid: report)
    response = client.post("/generate_report", json={"run_id": "r1"})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["report"]["run_id"] == "r1"
    assert payload["report"]["run_date"].startswith("2024-06-01")


def test_generate_report_without_run_id_uses_latest(
    client, monkeypatch: pytest.MonkeyPatch
):
    latest = {"_id": "r2"}
    report = {"run_id": "r2", "status": "completed"}
    monkeypatch.setattr("server.operations.get_latest_run_log", lambda: latest)
    monkeypatch.setattr("server.operations.generate_report", lambda rid: report)

    response = client.post("/generate_report", json={})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["report"]["run_id"] == "r2"


def test_generate_report_without_runs(client, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("server.operations.get_latest_run_log", lambda: None)

    response = client.post("/generate_report", json={})
    assert response.status_code == 404
    assert response.get_json()["error"] == "No runs available to generate a report."
