"""Purpose-map endpoint tests with an injected fake LLM - no network, no model downloads."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.answer_service import AnswerService
from app.services.explain_service import ExplainService
from app.services.index_service import IndexService
from app.services.map_service import MapService

from test_answers import FakeEmbedding, FakeLLM, make_remote
from test_explain import APP_PY, SESSIONS_PY

MAP_REPLY = '[{"path": "src", "purpose": "The Flask framework package itself."}, {"path": "docs", "purpose": "Documentation."}]'


@pytest.fixture
def map_setup(tmp_path):
    remotes = tmp_path / "remotes"
    make_remote(
        remotes / "pallets" / "flask",
        {
            "src/flask/app.py": APP_PY,
            "src/flask/sessions.py": SESSIONS_PY,
            "docs/index.md": "# Docs\nHow flask works.\n",
            "README.md": "# Flask\n",
        },
    )
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes) + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        clone_timeout_s=30,
        answer_min_vector=0.0,  # fake embeddings: always "covered"
    )
    app = create_app(settings)
    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    llm = FakeLLM(reply=MAP_REPLY)
    app.state.llm_service = llm
    app.state.map_service = MapService(settings, app.state.index_service, llm)
    app.state.answer_service = AnswerService(settings, app.state.index_service, llm)
    app.state.explain_service = ExplainService(settings, app.state.index_service, llm)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    assert client.post("/repos/pallets/flask/index").status_code == 200
    return client, llm


def test_map_builds_and_caches(map_setup):
    client, llm = map_setup
    res = client.post("/repos/pallets/flask/map", json={})
    assert res.status_code == 200
    body = res.json()
    assert body["cached"] is False
    paths = {f["path"]: f for f in body["folders"]}
    assert paths["src"]["purpose"] == "The Flask framework package itself."
    assert paths["src"]["file_count"] == 2
    assert paths["docs"]["purpose"] == "Documentation."
    # grounded on the folders' real chunks
    assert "class Flask:" in llm.prompts[-1]
    # second build serves from cache
    res = client.get("/repos/pallets/flask/map")
    assert res.status_code == 200
    assert res.json()["cached"] is True


def test_map_get_404_before_build(map_setup):
    client, _ = map_setup
    assert client.get("/repos/pallets/flask/map").status_code == 404


def test_map_requires_index(tmp_path):
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(tmp_path / "remotes") + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        cors_allowed_origins=["https://github.com"],
    )
    client = TestClient(create_app(settings))
    assert client.post("/repos/pallets/flask/map", json={}).status_code == 404


def test_map_tolerates_messy_llm_json(map_setup):
    client, llm = map_setup
    llm.reply = '```json\n[{"path": "src/", "purpose": "Core package."}, {"path": "unknown", "purpose": "x"}]\n```'
    res = client.post("/repos/pallets/flask/map", json={})
    assert res.status_code == 200
    paths = {f["path"]: f for f in res.json()["folders"]}
    assert paths["src"]["purpose"] == "Core package."
    assert "unknown" not in paths


def test_map_line_fallback(map_setup):
    client, llm = map_setup
    llm.reply = "src: The framework package.\n- docs: Documentation files."
    res = client.post("/repos/pallets/flask/map", json={})
    paths = {f["path"]: f for f in res.json()["folders"]}
    assert paths["src"]["purpose"] == "The framework package."
    assert paths["docs"]["purpose"] == "Documentation files."


def test_beginner_style_reaches_the_prompt(map_setup):
    client, llm = map_setup
    client.post("/repos/pallets/flask/map", json={"style": "beginner"})
    assert "plain, everyday language" in llm.prompts[-1]
    client.post("/repos/pallets/flask/explain", json={"path": "src/flask/app.py", "kind": "file", "style": "beginner"})
    assert "plain, everyday language" in llm.prompts[-1]
    res = client.post("/repos/pallets/flask/ask", json={"question": "routing", "style": "beginner"})
    assert res.status_code == 200
    assert "plain, everyday language" in llm.prompts[-1]
    # normal style leaves prompts untouched
    client.post("/repos/pallets/flask/ask", json={"question": "routing"})
    assert "plain, everyday language" not in llm.prompts[-1]
