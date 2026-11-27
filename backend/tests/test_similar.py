"""Similar-repos endpoint tests with injected fake GitHub metadata/search, embedding and
LLM - no network, no model downloads. The fakes record their inputs for verification."""
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.similar_service import SimilarService

META = {"description": "The Python micro framework for building web applications.",
        "language": "Python", "topics": ["flask", "web-framework", "python", "jinja", "werkzeug"]}

CANDIDATES = [
    {"full_name": "pallets/werkzeug", "description": "The comprehensive WSGI web application library.",
     "stars": 6500, "language": "Python", "topics": ["werkzeug", "wsgi", "python"]},
    {"full_name": "pallets/jinja", "description": "A very fast and expressive template engine.",
     "stars": 9900, "language": "Python", "topics": ["jinja", "templating", "python"]},
    {"full_name": "encode/starlette", "description": "The little ASGI framework that shines.",
     "stars": 10000, "language": "Python", "topics": ["asgi", "web-framework", "python"]},
    {"full_name": "pallets/flask", "description": "self - must be excluded",
     "stars": 1, "language": "Python", "topics": ["flask"]},
]

REASONS = json.dumps([
    {"full_name": "pallets/werkzeug", "reason": "Flask is built on it - read it to understand requests and responses underneath."},
    {"full_name": "pallets/jinja", "reason": "The template engine Flask renders with; shows how template inheritance really works."},
    {"full_name": "encode/starlette", "reason": "A modern async take on the same micro-framework idea, useful for contrast."},
])


class FakeLLM:
    provider = "fake"
    model = "fake-1"

    def __init__(self, reply=REASONS):
        self.reply = reply
        self.prompts: list[str] = []

    async def generate(self, prompt: str, *, max_tokens=None) -> str:
        self.prompts.append(prompt)
        return self.reply


class FakeEmbedding:
    """Deterministic bag-of-words vectors; cosine reflects token overlap."""

    def _embed(self, docs):
        vectors = []
        for doc in docs:
            vec = [0.0] * 16
            for token in doc.lower().split():
                vec[int(hashlib.md5(token.encode()).hexdigest(), 16) % 16] += 1.0
            vectors.append(vec)
        return vectors

    __call__ = embed_documents = embed_query = lambda self, input: self._embed(input)


def make_client(tmp_path, *, reply=REASONS, meta=META, search_results=None, search_fail_first=False):
    """Build an app whose SimilarService talks to fakes. search_results may be a list of
    per-call result lists to exercise the widening fallback."""
    settings = Settings(repo_store_dir=str(tmp_path / "store"), chroma_dir=str(tmp_path / "chroma"))
    app = create_app(settings)
    llm = FakeLLM(reply)
    app.state.llm_service = llm
    calls: list[str] = []

    async def fake_meta(full_name: str) -> dict:
        return dict(meta)

    batches = list(search_results) if search_results is not None else [CANDIDATES]

    async def fake_search(query: str, per_page: int) -> list[dict]:
        calls.append(query)
        batch = batches[min(len(calls) - 1, len(batches) - 1)]
        return [dict(c) for c in batch]

    app.state.similar_service = SimilarService(
        settings, llm, meta_fetcher=fake_meta, searcher=fake_search, embedding_function=FakeEmbedding()
    )
    return TestClient(app), llm, calls


def test_similar_generate_returns_grounded_reasons(tmp_path):
    client, llm, calls = make_client(tmp_path)
    res = client.post("/repos/pallets/flask/similar")
    assert res.status_code == 200
    body = res.json()
    assert body["cached"] is False
    names = [r["full_name"] for r in body["similar"]]
    assert "pallets/flask" not in names  # the repo itself is excluded
    # ranked by topic/project closeness to flask, not stars: scores are between 0 and 1
    # and strictly descending
    scores = [r["similarity"] for r in body["similar"]]
    assert all(0.0 <= x <= 1.0 for x in scores)
    assert scores == sorted(scores, reverse=True)
    assert len(names) == 3
    reasons = {r["full_name"]: r["reason"] for r in body["similar"]}
    assert "Flask is built on it" in reasons["pallets/werkzeug"]
    assert body["similar"][0]["shared_topics"]  # overlap with flask's topics recorded
    # one query per meaningful topic; the repo's own name-topic ("flask") is skipped
    assert calls[0] == "topic:web-framework language:Python"
    assert not any(c.startswith("topic:flask ") for c in calls)
    assert "language:Python" not in calls  # topics delivered, so no bare-language rescue
    # the LLM grounded on the metadata, not thin air
    assert "comprehensive WSGI" in llm.prompts[-1]
    assert "pallets/flask" in llm.prompts[-1]


def test_similar_reason_falls_back_to_description(tmp_path):
    client, _, _ = make_client(tmp_path, reply="not json at all, no repo lines here")
    body = client.post("/repos/pallets/flask/similar").json()
    reasons = {r["full_name"]: r["reason"] for r in body["similar"]}
    assert reasons["pallets/werkzeug"] == "The comprehensive WSGI web application library."


def test_similar_tolerates_messy_llm_lines(tmp_path):
    messy = "Here you go:\n- pallets/werkzeug: read it to see what sits under Flask\n* encode/starlette - async contrast\n"
    client, _, _ = make_client(tmp_path, reply=messy)
    body = client.post("/repos/pallets/flask/similar").json()
    reasons = {r["full_name"]: r["reason"] for r in body["similar"]}
    assert reasons["pallets/werkzeug"].startswith("read it to see")
    assert reasons["encode/starlette"] == "async contrast"
    assert reasons["pallets/jinja"] == "A very fast and expressive template engine."  # fallback


def test_similar_falls_back_to_language_query_when_topics_deliver_little(tmp_path):
    # every topic query returns nearly nothing; the language query saves the day
    client, _, calls = make_client(tmp_path, search_results=[[CANDIDATES[0]], [], [], CANDIDATES])
    body = client.post("/repos/pallets/flask/similar").json()
    assert len(body["similar"]) == 3
    assert calls[-1] == "language:Python"  # the widening fallback ran


def test_similar_caches_and_get_before_generate_is_404(tmp_path):
    client, _, calls = make_client(tmp_path)
    assert client.get("/repos/pallets/flask/similar").status_code == 404
    assert client.post("/repos/pallets/flask/similar").status_code == 200
    res = client.get("/repos/pallets/flask/similar")
    assert res.status_code == 200 and res.json()["cached"] is True
    n_calls = len(calls)
    assert client.get("/repos/pallets/flask/similar").status_code == 200
    assert len(calls) == n_calls  # cached reads never search again


def test_similar_beginner_style_reaches_prompt(tmp_path):
    client, llm, _ = make_client(tmp_path)
    res = client.post("/repos/pallets/flask/similar", json={"style": "beginner"})
    assert res.status_code == 200
    assert "plain, everyday language" in llm.prompts[-1]


def test_similarity_ranking_beats_star_count(tmp_path):
    # a mega-star repo with nothing in common must rank below a low-star close match
    odd = {"full_name": "some/awesome-list", "description": "A curated list of awesome things.",
           "stars": 300000, "language": "", "topics": ["awesome", "list"]}
    close = {"full_name": "pallets/werkzeug2", "description": "WSGI web application library for Python.",
             "stars": 5, "language": "Python", "topics": ["werkzeug", "web-framework", "python"]}
    client, _, _ = make_client(tmp_path, search_results=[[odd, close, CANDIDATES[1]]])
    body = client.post("/repos/pallets/flask/similar").json()
    names = [r["full_name"] for r in body["similar"]]
    assert names.index("pallets/werkzeug2") < names.index("some/awesome-list")
    by_name = {r["full_name"]: r for r in body["similar"]}
    assert by_name["pallets/werkzeug2"]["similarity"] > by_name["some/awesome-list"]["similarity"]


def test_similar_reports_search_failure_as_502(tmp_path):
    settings_error = []
    client, _, _ = make_client(tmp_path, search_results=[[]])
    res = client.post("/repos/pallets/flask/similar")
    assert res.status_code == 502
    assert "no repositories similar" in res.json()["detail"]
