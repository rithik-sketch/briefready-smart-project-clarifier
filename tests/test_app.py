from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import app as briefready_app
import database
from api.index import VercelPathMiddleware


@pytest.fixture
def client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_briefready.db"
    database.init_db(test_db)

    monkeypatch.setattr(briefready_app, "create_project", lambda **kw: database.create_project(**kw, db_path=test_db))
    monkeypatch.setattr(briefready_app, "list_projects", lambda **kw: database.list_projects(**kw, db_path=test_db))
    monkeypatch.setattr(briefready_app, "get_project", lambda pid: database.get_project(pid, db_path=test_db))
    monkeypatch.setattr(briefready_app, "update_project", lambda pid, upd: database.update_project(pid, upd, db_path=test_db))
    monkeypatch.setattr(briefready_app, "delete_project", lambda pid: database.delete_project(pid, db_path=test_db))

    briefready_app.app.config["TESTING"] = True
    with briefready_app.app.test_client() as c:
        yield c


def test_health_and_status_demo_mode(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ok"
    assert body["gemini_configured"] is False
    assert body["mode"] == "demo"


@pytest.mark.parametrize(
    ("original_path", "query_string", "expected_query"),
    [
        ("/", "__vercel_path=%2F", ""),
        (
            "/api/projects",
            "__vercel_path=%2Fapi%2Fprojects&search=Shop",
            "search=Shop",
        ),
    ],
)
def test_vercel_rewrite_restores_original_path_and_query(
    original_path, query_string, expected_query
):
    captured = {}

    def downstream(environ, start_response):
        captured["path"] = environ["PATH_INFO"]
        captured["query"] = environ["QUERY_STRING"]
        return [b"ok"]

    middleware = VercelPathMiddleware(downstream)
    environ = {
        "PATH_INFO": "/api/index",
        "QUERY_STRING": query_string,
    }

    assert list(middleware(environ, lambda *_args: None)) == [b"ok"]
    assert captured["path"] == original_path
    assert captured["query"] == expected_query


def test_analyze_empty_and_long_input(client):
    res_empty = client.post("/api/analyze", json={"title": "Test", "client_request": "   "})
    assert res_empty.status_code == 400

    res_long = client.post("/api/analyze", json={"title": "Test", "client_request": "x" * 9000})
    assert res_long.status_code == 400


def test_analyze_demo_mode_and_persistence(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = client.post(
        "/api/analyze",
        json={
            "title": "Modern Shopping Website",
            "client_request": "Build a modern shopping website as soon as possible with payment facilities.",
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["mode"] == "demo"
    assert data["project"]["id"] is not None
    assert len(data["analysis"]["confirmed_requirements"]) >= 2
    assert len(data["analysis"]["unclear_requirements"]) >= 2
    assert len(data["questions"]) >= 3
    assert "To be confirmed" in data["brief"]["timeline"]

    # Verify SQLite persistence & CRUD
    pid = data["project"]["id"]
    list_res = client.get("/api/projects?search=Shopping")
    assert list_res.status_code == 200
    assert len(list_res.get_json()["projects"]) == 1

    upd_res = client.put(f"/api/projects/{pid}", json={"status": "Ready"})
    assert upd_res.status_code == 200
    assert upd_res.get_json()["project"]["status"] == "Ready"

    del_res = client.delete(f"/api/projects/{pid}")
    assert del_res.status_code == 200
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_analyze_mocked_gemini(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    gemini_json = {
        "project_summary": "E-commerce site with payments.",
        "confirmed_requirements": [
            {"requirement": "Shopping website", "supporting_phrase": "shopping website"},
            {"requirement": "Payment facilities", "supporting_phrase": "payment facilities"},
        ],
        "unclear_requirements": [
            {"requirement": "Modern design", "supporting_phrase": "modern", "reason": "Not defined"}
        ],
        "missing_requirements": [{"requirement": "Target date", "impact": "No timeline"}],
        "vague_terms": [{"term": "modern", "explanation": "Subjective"}],
        "evidence": [
            {
                "requirement": "Shopping website",
                "original_phrase": "shopping website",
                "classification": "Confirmed",
                "explanation": "Explicitly stated",
            }
        ],
        "client_questions": [{"priority": "High", "question": "What is the launch date?", "reason": "Timeline"}],
        "deliverables": [{"title": "Storefront & cart", "based_on": "Shopping website"}],
        "pending_decisions": ["Choose payment gateway"],
        "technical_constraints": "To be confirmed",
        "timeline": "To be confirmed",
        "responsibilities": "To be confirmed",
    }

    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(text=json.dumps(gemini_json))
    monkeypatch.setattr("services.ai_service.get_genai_client", lambda k: mock_client)

    res = client.post(
        "/api/analyze",
        json={
            "title": "Shop",
            "client_request": "Build a modern shopping website as soon as possible with payment facilities.",
        },
    )
    assert res.status_code == 200
    body = res.get_json()
    assert body["mode"] == "gemini"
    assert body["analysis"]["confidence"]["evidence_supported_count"] == 2
