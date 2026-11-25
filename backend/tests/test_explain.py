"""Explain endpoint tests with an injected fake LLM - no network, no model downloads."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.explain_service import ExplainService
from app.services.index_service import IndexService

from test_answers import FakeEmbedding, FakeLLM, make_remote

APP_PY = '''"""The application object and routing."""

class Flask:
    """The application object."""

    def route(self, rule):
        """Decorate a view to map a URL."""
        return rule
'''

SESSIONS_PY = '''"""Session support."""

class SecureCookieSession:
    """A session stored in a signed cookie."""
'''


@pytest.fixture
def explain_setup(tmp_path):
    remotes = tmp_path / "remotes"
    make_remote(
        remotes / "pallets" / "flask",
        {
            "src/flask/app.py": APP_PY,
            "src/flask/sessions.py": SESSIONS_PY,
            "run.py": "from src.flask.app import Flask\n",
            "README.md": "# Flask\nA tiny web framework for tests.\n",
        },
    )
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes) + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        clone_timeout_s=30,
    )
    app = create_app(settings)
    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    llm = FakeLLM(reply="app.py defines the Flask application object and routing [1][2].")
    app.state.llm_service = llm
    app.state.explain_service = ExplainService(settings, app.state.index_service, llm)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    assert client.post("/repos/pallets/flask/index").status_code == 200
    return client, llm


def test_explain_file_cites_only_that_file(explain_setup):
    client, llm = explain_setup
    res = client.post("/repos/pallets/flask/explain", json={"path": "src/flask/app.py", "kind": "file"})
    assert res.status_code == 200
    body = res.json()
    assert body["grounded"] is True
    assert body["citations"], "a real file must produce citations"
    assert all(c["path"] == "src/flask/app.py" for c in body["citations"])
    # grounded on the file's actual contents
    assert "class Flask:" in llm.prompts[-1]
    assert "sessions.py" not in llm.prompts[-1]


def test_explain_folder_covers_its_files(explain_setup):
    client, llm = explain_setup
    res = client.post("/repos/pallets/flask/explain", json={"path": "src/flask", "kind": "folder"})
    assert res.status_code == 200
    body = res.json()
    assert body["grounded"] is True
    paths = {c["path"] for c in body["citations"]}
    assert "src/flask/app.py" in paths and "src/flask/sessions.py" in paths
    assert "class SecureCookieSession:" in llm.prompts[-1]
    # folder context: the file list and the referencing files reach the prompt
    assert "- src/flask/app.py" in llm.prompts[-1]
    assert "- src/flask/sessions.py" in llm.prompts[-1]
    assert "run.py" in llm.prompts[-1]


def test_explain_unknown_path_declines_without_llm(explain_setup):
    client, llm = explain_setup
    prompts_before = len(llm.prompts)
    res = client.post("/repos/pallets/flask/explain", json={"path": "assets/logo.png", "kind": "file"})
    assert res.status_code == 200
    body = res.json()
    assert body["grounded"] is False
    assert body["citations"] == []
    assert "no indexed code" in body["answer"]
    assert len(llm.prompts) == prompts_before  # the LLM was never asked


def test_explain_requires_index(tmp_path):
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(tmp_path / "remotes") + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        cors_allowed_origins=["https://github.com"],
    )
    client = TestClient(create_app(settings))
    res = client.post("/repos/pallets/flask/explain", json={"path": "app.py", "kind": "file"})
    assert res.status_code == 404


def test_explain_rejects_bad_kind(explain_setup):
    client, _ = explain_setup
    res = client.post("/repos/pallets/flask/explain", json={"path": "src", "kind": "everything"})
    assert res.status_code == 422
