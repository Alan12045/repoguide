"""Impact-view endpoint tests with injected fake embedding and LLM - no network."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.impact_service import ImpactService
from app.services.index_service import IndexService

from test_answers import FakeEmbedding, FakeLLM, make_remote

# A tiny dependency chain: app imports sessions, sessions imports helpers,
# views imports app. Changing helpers should ripple out to everything.
HELPERS_PY = '''"""Signing helpers."""

def sign(value):
    """Sign a value."""
    return value
'''

SESSIONS_PY = '''"""Session support."""

from .helpers import sign


class SecureCookieSession:
    """A session stored in a signed cookie."""
'''

APP_PY = '''"""The application object."""

from flask.sessions import SecureCookieSession


class Flask:
    """The application object."""
'''

VIEWS_PY = '''"""Views."""

from src.flask.app import Flask


def index():
    return Flask()
'''

STANDALONE_PY = '''"""Nothing imports this."""


def lonely():
    return 1
'''


@pytest.fixture
def impact_setup(tmp_path):
    remotes = tmp_path / "remotes"
    make_remote(
        remotes / "pallets" / "flask",
        {
            "src/flask/helpers.py": HELPERS_PY,
            "src/flask/sessions.py": SESSIONS_PY,
            "src/flask/app.py": APP_PY,
            "src/flask/views.py": VIEWS_PY,
            "src/flask/standalone.py": STANDALONE_PY,
            # Mentions "sessions" and "helpers" in prose - prose is not a dependency.
            "README.md": "# Flask\nImport the sessions and helpers modules to get started.\n",
            "docs/guide.md": "# Guide\nTo use sessions, import them from flask.\n",
        },
    )
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes) + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        clone_timeout_s=30,
        answer_min_vector=0.0,
    )
    app = create_app(settings)
    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    llm = FakeLLM(reply="Changing helpers.py means re-testing sessions, app and views.")
    app.state.llm_service = llm
    app.state.impact_service = ImpactService(settings, app.state.index_service, llm, app.state.repo_service)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    assert client.post("/repos/pallets/flask/index").status_code == 200
    return client, llm


def test_impact_builds_graph(impact_setup):
    client, llm = impact_setup
    res = client.post("/repos/pallets/flask/impact", json={"path": "src/flask/helpers.py"})
    assert res.status_code == 200
    body = res.json()
    assert body["cached"] is False
    assert body["used_by"] == ["src/flask/sessions.py"]
    # blast radius: sessions -> app -> views all transitively depend on helpers
    assert body["blast_radius"] == 3
    assert set(body["blast_sample"]) == {"src/flask/sessions.py", "src/flask/app.py", "src/flask/views.py"}
    assert "re-testing" in body["summary"]
    # the summary prompt is grounded in the real lists
    prompt = llm.prompts[-1]
    assert "src/flask/sessions.py" in prompt
    assert "def sign" in prompt


def test_impact_reports_uses(impact_setup):
    client, _ = impact_setup
    res = client.post("/repos/pallets/flask/impact", json={"path": "src/flask/sessions.py"})
    body = res.json()
    assert body["uses"] == ["src/flask/helpers.py"]
    assert body["used_by"] == ["src/flask/app.py"]
    assert body["blast_radius"] == 2  # app, views


def test_impact_leaf_file_has_no_dependents(impact_setup):
    client, llm = impact_setup
    res = client.post("/repos/pallets/flask/impact", json={"path": "src/flask/standalone.py"})
    body = res.json()
    assert body["uses"] == []
    assert body["used_by"] == []
    assert body["blast_radius"] == 0


def test_impact_prose_is_not_a_dependency(impact_setup):
    client, _ = impact_setup
    res = client.post("/repos/pallets/flask/impact", json={"path": "src/flask/sessions.py"})
    body = res.json()
    assert "README.md" not in body["used_by"]
    assert "docs/guide.md" not in body["used_by"]
    assert "README.md" not in body["blast_sample"]


def test_impact_caches_per_file(impact_setup):
    client, _ = impact_setup
    client.post("/repos/pallets/flask/impact", json={"path": "src/flask/helpers.py"})
    res = client.get("/repos/pallets/flask/impact", params={"path": "src/flask/helpers.py"})
    assert res.status_code == 200
    assert res.json()["cached"] is True
    # a different file is not confused with the cached one
    assert client.get("/repos/pallets/flask/impact", params={"path": "src/flask/views.py"}).status_code == 404


def test_impact_unknown_path_still_answers(impact_setup):
    client, _ = impact_setup
    res = client.post("/repos/pallets/flask/impact", json={"path": "src/flask/nope.py"})
    assert res.status_code == 200
    body = res.json()
    assert body["uses"] == [] and body["used_by"] == []
    assert "not indexed" in body["summary"].lower() or "no indexed" in body["summary"].lower()


def test_impact_requires_index(tmp_path):
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(tmp_path / "remotes") + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        cors_allowed_origins=["https://github.com"],
    )
    client = TestClient(create_app(settings))
    assert client.post("/repos/pallets/flask/impact", json={"path": "x.py"}).status_code == 404


def test_beginner_style_reaches_the_prompt(impact_setup):
    client, llm = impact_setup
    res = client.post("/repos/pallets/flask/impact", json={"path": "src/flask/helpers.py", "style": "beginner"})
    assert "plain, everyday language" in llm.prompts[-1]
    assert res.json()["style"] == "beginner"


def test_both_styles_cache_separately(impact_setup):
    client, llm = impact_setup
    client.post("/repos/pallets/flask/impact", json={"path": "src/flask/helpers.py"})
    client.post("/repos/pallets/flask/impact", json={"path": "src/flask/helpers.py", "style": "beginner"})
    # the graph lists are identical across styles; only the wording differs
    normal = client.get("/repos/pallets/flask/impact", params={"path": "src/flask/helpers.py"}).json()
    plain = client.get("/repos/pallets/flask/impact", params={"path": "src/flask/helpers.py", "style": "beginner"}).json()
    assert normal["cached"] is True and normal["style"] == "normal"
    assert plain["cached"] is True and plain["style"] == "beginner"
    assert normal["used_by"] == plain["used_by"]
    assert normal["blast_radius"] == plain["blast_radius"]
