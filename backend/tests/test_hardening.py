"""Hardening tests: rate limiting, concurrent-index guard, LLM transient retries."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.index_service import IndexService
from app.services.llm_service import LLMError, LLMService

from test_answers import FakeEmbedding, make_remote


def make_settings(tmp_path, **overrides):
    base = dict(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(tmp_path / "remotes") + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        clone_timeout_s=30,
        llm_retry_backoff_s=0.0,
        feedback_path=str(tmp_path / "feedback.jsonl"),
    )
    return Settings(**(base | overrides))


# ---- rate limiting --------------------------------------------------------


def test_mutating_calls_are_rate_limited(tmp_path):
    make_remote(tmp_path / "remotes" / "pallets" / "flask", {"a.py": "x = 1\n"})
    settings = make_settings(tmp_path, rate_limit_requests=3, rate_limit_window_s=60)
    client = TestClient(create_app(settings))
    for _ in range(3):
        assert client.post("/repos", json={"repo": "pallets/flask"}).status_code in (200, 201)
    res = client.post("/repos", json={"repo": "pallets/flask"})
    assert res.status_code == 429
    assert "try again in" in res.json()["detail"]
    assert res.headers["Retry-After"]
    assert int(res.headers["Retry-After"]) <= 60


def test_reads_and_health_are_not_limited(tmp_path):
    make_remote(tmp_path / "remotes" / "pallets" / "flask", {"a.py": "x = 1\n"})
    settings = make_settings(tmp_path, rate_limit_requests=1, rate_limit_window_s=60)
    client = TestClient(create_app(settings))
    client.post("/repos", json={"repo": "pallets/flask"})  # uses the single allowed slot
    assert client.get("/health").status_code == 200
    assert client.get("/repos").status_code == 200
    assert client.get("/repos").status_code == 200


def test_rate_limit_can_be_disabled(tmp_path):
    make_remote(tmp_path / "remotes" / "pallets" / "flask", {"a.py": "x = 1\n"})
    settings = make_settings(tmp_path, rate_limit_requests=0)
    client = TestClient(create_app(settings))
    for _ in range(5):
        assert client.post("/repos", json={"repo": "pallets/flask"}).status_code in (200, 201)


# ---- concurrent index guard -----------------------------------------------


def test_second_index_run_gets_409(tmp_path):
    make_remote(tmp_path / "remotes" / "pallets" / "flask", {"a.py": "x = 1\n"})
    settings = make_settings(tmp_path)
    app = create_app(settings)
    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    # simulate a run already in flight
    app.state.index_service._indexing.add("pallets/flask")
    res = client.post("/repos/pallets/flask/index")
    assert res.status_code == 409
    assert "already being indexed" in res.json()["detail"]
    # once it finishes, indexing works again
    app.state.index_service._indexing.discard("pallets/flask")
    assert client.post("/repos/pallets/flask/index").status_code == 200


# ---- LLM transient retries -------------------------------------------------


def test_transient_failure_is_retried(tmp_path):
    settings = make_settings(tmp_path, llm_max_retries=1)
    service = LLMService(settings)
    calls = []

    async def flaky(prompt, max_tokens):
        calls.append(1)
        if len(calls) == 1:
            raise LLMError("gemini returned HTTP 502", transient=True)
        return "recovered"

    service._generate_once = flaky
    assert asyncio.run(service.generate("hi")) == "recovered"
    assert len(calls) == 2


def test_permanent_failure_is_not_retried(tmp_path):
    settings = make_settings(tmp_path, llm_max_retries=1)
    service = LLMService(settings)
    calls = []

    async def broken(prompt, max_tokens):
        calls.append(1)
        raise LLMError("gemini returned HTTP 400: bad request")

    service._generate_once = broken
    with pytest.raises(LLMError):
        asyncio.run(service.generate("hi"))
    assert len(calls) == 1


def test_transient_failure_gives_up_after_retries(tmp_path):
    settings = make_settings(tmp_path, llm_max_retries=2)
    service = LLMService(settings)
    calls = []

    async def down(prompt, max_tokens):
        calls.append(1)
        raise LLMError("gemini returned HTTP 503", transient=True)

    service._generate_once = down
    with pytest.raises(LLMError):
        asyncio.run(service.generate("hi"))
    assert len(calls) == 3
