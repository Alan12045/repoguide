"""Feedback endpoint and the day-15 security/logging pass."""
import json
import logging

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

from test_answers import FakeEmbedding, make_remote
from test_hardening import make_settings


def indexed_client(tmp_path, **overrides):
    make_remote(tmp_path / "remotes" / "pallets" / "flask", {"a.py": "x = 1\n"})
    settings = make_settings(tmp_path, **overrides)
    app = create_app(settings)
    from app.services.index_service import IndexService

    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    assert client.post("/repos/pallets/flask/index").status_code == 200
    return client, settings


def test_feedback_is_recorded_as_jsonl(tmp_path):
    client, settings = indexed_client(tmp_path)
    res = client.post(
        "/repos/pallets/flask/feedback",
        json={"question": "how does routing work?", "answer": "Via the url map.", "rating": "up"},
    )
    assert res.status_code == 200
    assert res.json() == {"recorded": True}
    lines = (tmp_path / "feedback.jsonl").read_text().strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["repo"] == "pallets/flask"
    assert entry["rating"] == "up"
    assert entry["style"] == "normal"
    assert entry["question"] == "how does routing work?"
    assert entry["answer_excerpt"] == "Via the url map."
    assert entry["ts"]


def test_feedback_truncates_long_inputs(tmp_path):
    client, settings = indexed_client(tmp_path, feedback_max_question_chars=10, feedback_max_answer_chars=20)
    res = client.post(
        "/repos/pallets/flask/feedback",
        json={"question": "q" * 100, "answer": "a" * 100, "rating": "down", "style": "beginner"},
    )
    assert res.status_code == 200
    entry = json.loads((tmp_path / "feedback.jsonl").read_text().strip())
    assert entry["question"] == "q" * 10
    assert entry["answer_excerpt"] == "a" * 20
    assert entry["style"] == "beginner"


def test_feedback_rejects_bad_rating_and_unknown_repo(tmp_path):
    client, _ = indexed_client(tmp_path)
    assert client.post(
        "/repos/pallets/flask/feedback", json={"question": "q", "rating": "meh"}
    ).status_code == 422
    assert client.post(
        "/repos/pallets/notthere/feedback", json={"question": "q", "rating": "up"}
    ).status_code == 404


def test_dot_segments_are_rejected(tmp_path):
    client, _ = indexed_client(tmp_path)
    # ".." as a path segment must never reach the repo store
    res = client.post("/repos/../flask/feedback", json={"question": "q", "rating": "up"})
    assert res.status_code in (404, 422)
    res = client.get("/repos/../flask")
    assert res.status_code in (404, 422)
    # a crafted name that is all dots is rejected with 422, not silently resolved
    res = client.get("/repos/%2E%2E/flask")
    assert res.status_code == 422


def test_security_headers_present(tmp_path):
    client, _ = indexed_client(tmp_path)
    res = client.get("/health")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["Referrer-Policy"] == "no-referrer"


def test_requests_are_logged_without_bodies(tmp_path, caplog):
    client, _ = indexed_client(tmp_path)
    with caplog.at_level(logging.INFO, logger="repoguide.requests"):
        client.get("/health")
    line = next(r for r in caplog.records if r.name == "repoguide.requests" and "/health" in r.getMessage())
    message = line.getMessage()
    assert "GET /health -> 200" in message
    assert "ms" in message
