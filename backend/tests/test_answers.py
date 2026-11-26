"""Answer and summary endpoint tests with an injected fake LLM - no network, no model downloads.
The fake records its prompt so tests can verify what the services grounded on."""
import hashlib
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.answer_service import AnswerService
from app.services.index_service import IndexService
from app.services.llm_service import LLMUnavailable
from app.services.summary_service import SummaryService

PY_SOURCE = '''def route(url):
    """Map a URL to a view."""
    return url


class App:
    """The application object."""
'''


class FakeEmbedding:
    def _embed(self, docs):
        vectors = []
        for doc in docs:
            vec = [0.0] * 16
            for token in doc.lower().split():
                vec[int(hashlib.md5(token.encode()).hexdigest(), 16) % 16] += 1.0
            vectors.append(vec)
        return vectors

    __call__ = embed_documents = embed_query = lambda self, input: self._embed(input)

    def name(self):
        return "fake"


class FakeLLM:
    provider = "fake"
    model = "fake-1"

    def __init__(self, reply="Routing maps URLs to view functions [1]. See the App class [2]."):
        self.reply = reply
        self.prompts: list[str] = []

    async def generate(self, prompt: str, *, max_tokens=None) -> str:
        self.prompts.append(prompt)
        return self.reply


def make_remote(path, files: dict[str, str]) -> str:
    path.mkdir(parents=True)
    for rel, content in files.items():
        f = path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content)
    git = lambda *a: subprocess.run(
        ["git", "-C", str(path), "-c", "user.email=t@t", "-c", "user.name=t", *a],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-q", "-m", "init")
    return git("rev-parse", "HEAD")


@pytest.fixture
def answers_setup(tmp_path):
    remotes = tmp_path / "remotes"
    make_remote(
        remotes / "pallets" / "flask",
        {"src/flask/app.py": PY_SOURCE, "README.md": "# Flask\nA tiny web framework for tests.\n",
         "pyproject.toml": "[project]\nname='flask'\n"},
    )
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes) + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        clone_timeout_s=30,
        answer_chunk_k=4,
        answer_min_vector=0.0,  # fake embeddings: always "covered"; the refusal test tightens this
    )
    app = create_app(settings)
    app.state.index_service = IndexService(settings, app.state.parser_service, embedding_function=FakeEmbedding())
    llm = FakeLLM()
    app.state.llm_service = llm
    app.state.answer_service = AnswerService(settings, app.state.index_service, llm)
    app.state.summary_service = SummaryService(settings, app.state.repo_service, app.state.index_service, llm)
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    return client, llm


def test_ask_returns_answer_with_citations(answers_setup):
    client, llm = answers_setup
    assert client.post("/repos/pallets/flask/index").status_code == 200
    res = client.post("/repos/pallets/flask/ask", json={"question": "how does routing work"})
    assert res.status_code == 200
    body = res.json()
    assert "[1]" in body["answer"]
    assert body["provider"] == "fake"
    assert len(body["citations"]) == 4  # answer_chunk_k
    first = body["citations"][0]
    assert first["index"] == 1 and first["path"] and first["start_line"] >= 1
    # the prompt grounded on the question and real chunk contents
    assert "how does routing work" in llm.prompts[-1]
    assert "def route(url):" in llm.prompts[-1]


def test_ask_prompt_demands_repo_specific_answer(answers_setup):
    client, llm = answers_setup
    assert client.post("/repos/pallets/flask/index").status_code == 200
    res = client.post("/repos/pallets/flask/ask", json={"question": "what is a session"})
    assert res.status_code == 200
    prompt = llm.prompts[-1]
    # the prompt must steer the model away from generic definitions toward this repo's code
    assert "Stay specific to pallets/flask" in prompt
    assert "never a general textbook definition" in prompt


def test_ask_requires_index(answers_setup):
    client, _ = answers_setup
    assert client.post("/repos/pallets/flask/ask", json={"question": "q"}).status_code == 404


def test_ask_surfaces_llm_unavailable_as_503(answers_setup):
    client, llm = answers_setup
    client.post("/repos/pallets/flask/index")

    async def fail(prompt, *, max_tokens=None):
        raise LLMUnavailable("no LLM provider configured")

    llm.generate = fail
    res = client.post("/repos/pallets/flask/ask", json={"question": "q"})
    assert res.status_code == 503


def test_summary_generate_and_cache(answers_setup):
    client, llm = answers_setup
    res = client.post("/repos/pallets/flask/summary")
    assert res.status_code == 200
    body = res.json()
    assert body["cached"] is False
    assert body["summary"]
    assert "tiny web framework" in llm.prompts[-1]  # README reached the prompt
    assert "pyproject.toml" not in llm.prompts[-1] or "flask" in llm.prompts[-1]

    cached = client.get("/repos/pallets/flask/summary").json()
    assert cached["cached"] is True
    assert cached["summary"] == body["summary"]


def test_summary_requires_clone(answers_setup):
    client, _ = answers_setup
    assert client.post("/repos/nope/missing/summary").status_code == 404


def test_get_summary_before_generate_is_404(answers_setup):
    client, _ = answers_setup
    assert client.get("/repos/pallets/flask/summary").status_code == 404


def test_ask_declines_when_not_covered(answers_setup):
    """Tighten the honesty gate past any possible score: the answer declines, cites nothing,
    and never calls the LLM."""
    client, llm = answers_setup
    client.post("/repos/pallets/flask/index")
    client.app.state.answer_service._s.answer_min_vector = 99.0
    client.app.state.answer_service._s.answer_min_keyword = 1e9
    res = client.post("/repos/pallets/flask/ask", json={"question": "how do I bake sourdough bread"})
    assert res.status_code == 200
    body = res.json()
    assert body["grounded"] is False
    assert body["citations"] == []
    assert "could not find" in body["answer"]
    assert not llm.prompts
