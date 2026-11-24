"""Parser and indexing tests. Parsing runs on synthetic repos; indexing uses an injected
deterministic embedding function, so tests never download a model or touch the network."""
import hashlib
import subprocess

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.index_service import IndexService
from app.services.parser_service import ParserService

PY_SOURCE = '''"""Module docstring."""
import os


def route(url):
    """Map a URL to a view."""
    return os.path.normpath(url)


def helper_unused():
    pass


class App:
    """The application object."""

    def run(self):
        route("/")
'''

JS_SOURCE = """function greet(name) {\n  return `hi ${name}`;\n}\n\nclass Widget {\n  render() { return greet('w'); }\n}\n"""

MD_SOURCE = "# Title\n\n" + "\n\n".join(f"paragraph {i} of the readme file" for i in range(60))


class FakeEmbedding:
    """Deterministic bag-of-words-ish vectors: good enough for retrieval shape tests."""

    def _embed(self, docs):
        vectors = []
        for doc in docs:
            vec = [0.0] * 16
            for token in doc.lower().split():
                vec[int(hashlib.md5(token.encode()).hexdigest(), 16) % 16] += 1.0
            vectors.append(vec)
        return vectors

    def __call__(self, input):
        return self._embed(input)

    def embed_documents(self, input):
        return self._embed(input)

    def embed_query(self, input):
        return self._embed(input)

    def name(self):
        return "fake"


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
def index_settings(tmp_path):
    remotes = tmp_path / "remotes"
    make_remote(
        remotes / "pallets" / "flask",
        {"src/flask/app.py": PY_SOURCE, "web/ui.js": JS_SOURCE, "README.md": MD_SOURCE,
         "node_modules/skip.js": JS_SOURCE, "logo.png.txt": "not code\n"},
    )
    return Settings(
        repo_store_dir=str(tmp_path / "store"),
        clone_url_template="file://" + str(remotes) + "/{repo}",
        chroma_dir=str(tmp_path / "chroma"),
        clone_timeout_s=30,
    )


@pytest.fixture
def parser(index_settings) -> ParserService:
    return ParserService(index_settings)


def _write(tmp_path, rel, content):
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_parser_extracts_python_symbols(parser, tmp_path):
    root = tmp_path
    chunks = parser.parse_file(root, _write(root, "app.py", PY_SOURCE))
    by_symbol = {c.symbol: c for c in chunks}
    assert set(by_symbol) == {"route", "helper_unused", "App"}
    assert by_symbol["route"].kind == "function"
    assert by_symbol["App"].kind == "class"
    route = by_symbol["route"]
    assert route.text.startswith("def route(url):")
    assert route.text.endswith("normpath(url)")
    assert route.end_line - route.start_line == 2
    # methods stay inside the class chunk, not emitted twice
    assert "def run" in by_symbol["App"].text


def test_parser_extracts_javascript_symbols(parser, tmp_path):
    chunks = parser.parse_file(tmp_path, _write(tmp_path, "ui.js", JS_SOURCE))
    assert {c.symbol for c in chunks} == {"greet", "Widget"}


def test_parser_windows_plain_text(parser, tmp_path, index_settings):
    chunks = parser.parse_file(tmp_path, _write(tmp_path, "README.md", MD_SOURCE))
    assert all(c.kind == "text" for c in chunks)
    assert len(chunks) > 1 or len(MD_SOURCE.splitlines()) <= index_settings.chunk_fallback_lines
    assert chunks[0].start_line == 1


def test_iter_files_respects_skip_dirs_and_cap(parser, tmp_path, index_settings):
    _write(tmp_path, "app.py", PY_SOURCE)
    _write(tmp_path, "ui.js", JS_SOURCE)
    _write(tmp_path, "node_modules/skip.js", JS_SOURCE)
    files = parser._iter_files(tmp_path)
    names = [f.name for f in files]
    assert "skip.js" not in names  # node_modules skipped
    assert "app.py" in names and "ui.js" in names
    index_settings.max_repo_files = 1
    assert len(ParserService(index_settings)._iter_files(tmp_path)) == 1


@pytest.fixture
def index_client(index_settings):
    app = create_app(index_settings)
    app.state.index_service = IndexService(index_settings, app.state.parser_service, embedding_function=FakeEmbedding())
    client = TestClient(app)
    assert client.post("/repos", json={"repo": "pallets/flask"}).status_code == 201
    return client


def test_index_status_and_search(index_client):
    res = index_client.post("/repos/pallets/flask/index")
    assert res.status_code == 200
    body = res.json()
    assert body["indexed"] is True
    assert body["chunk_count"] > 0
    assert body["by_language"].get("python") == 3  # route, helper_unused, App
    assert body["file_count"] == 4  # app.py, ui.js, README.md, logo.png.txt; node_modules skipped

    status = index_client.get("/repos/pallets/flask/index").json()
    assert status["chunk_count"] == body["chunk_count"]

    res = index_client.post("/repos/pallets/flask/search", json={"query": "route a URL", "k": 3})
    assert res.status_code == 200
    hits = res.json()["hits"]
    assert len(hits) == 3
    assert all({"path", "start_line", "end_line", "kind", "score", "text"} <= set(h) for h in hits)


def test_reindex_replaces_collection(index_client):
    first = index_client.post("/repos/pallets/flask/index").json()
    second = index_client.post("/repos/pallets/flask/index").json()
    assert first["chunk_count"] == second["chunk_count"]


def test_index_requires_clone(index_client):
    assert index_client.post("/repos/nope/missing/index").status_code == 404


def test_search_requires_index(index_client):
    res = index_client.post("/repos/pallets/flask/search", json={"query": "anything"})
    assert res.status_code == 404
    assert index_client.get("/repos/pallets/flask/index").status_code == 404


def test_hybrid_search_finds_keyword_matches(index_client):
    """An exact identifier the embeddings may not capture is found by the keyword half."""
    index_client.post("/repos/pallets/flask/index")
    res = index_client.post("/repos/pallets/flask/search", json={"query": "helper_unused", "k": 3})
    hits = res.json()["hits"]
    assert any("helper_unused" in h["text"] for h in hits)
    assert any("keyword" in (h["origin"] or "") for h in hits)


def test_vector_only_mode_marks_no_keyword_origin(tmp_path):
    """search_hybrid=False keeps the pre-day-7 behavior: vector hits only, no origin label."""
    from app.services.index_service import IndexService
    from app.services.parser_service import ParserService

    src = tmp_path / "repo"
    (src / "mod.py").parent.mkdir(parents=True)
    (src / "mod.py").write_text("def route(url):\n    return url\n")
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        chroma_dir=str(tmp_path / "chroma2"),
        search_hybrid=False,
    )
    index = IndexService(settings, ParserService(settings), embedding_function=FakeEmbedding())
    index.index_repo("a/b", src)
    hits = index.search("a/b", "route", 2)
    assert hits and all(h.origin is None for h in hits)
