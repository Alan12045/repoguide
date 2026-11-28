"""Reranker tests with an injected fake ranker - no model downloads, no network."""
import hashlib
import subprocess

import pytest

from app.core.config import Settings
from app.services.index_service import IndexService
from app.services.parser_service import ParserService
from app.services.rerank_service import RerankService

FILES = {
    "src/flask/sessions.py": '''class SecureCookieSessionInterface:
    """Stores session data into a cryptographically signed cookie."""
''',
    "src/flask/templating.py": '''def render_template(template_name):
    """Render a Jinja template with the given context."""
''',
    "src/flask/cli.py": '''def run_command():
    """Start the development server from the command line."""
''',
    "README.md": "# Flask\nA tiny web framework for tests.\n",
    "pyproject.toml": "[project]\nname='flask'\n",
}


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


class FakeRanker:
    """Scores passages by how many query words they contain - deterministic."""

    def __init__(self):
        self.calls: list[tuple[str, int]] = []

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        self.calls.append((query, len(passages)))
        words = set(query.lower().split())
        return [len(words & set(p.lower().split())) / max(1, len(words)) for p in passages]


def make_index(tmp_path, *, reranker=None, settings_extra=None):
    remotes = tmp_path / "remotes" / "pallets" / "flask"
    remotes.mkdir(parents=True)
    for rel, content in FILES.items():
        f = remotes / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content)
    git = lambda *a: subprocess.run(
        ["git", "-C", str(remotes), "-c", "user.email=t@t", "-c", "user.name=t", *a],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-q", "-m", "init")
    settings = Settings(
        repo_store_dir=str(tmp_path / "store"),
        chroma_dir=str(tmp_path / "chroma"),
        clone_url_template="file://" + str(tmp_path / "remotes") + "/{repo}",
        **(settings_extra or {}),
    )
    import asyncio

    from app.services.repo_service import RepoService

    repos = RepoService(settings)
    asyncio.run(repos.clone("pallets/flask"))
    index = IndexService(settings, ParserService(settings), embedding_function=FakeEmbedding(), reranker=reranker)
    from pathlib import Path

    index.index_repo("pallets/flask", Path(settings.repo_store_dir) / "pallets" / "flask")
    return index


def test_rerank_reorders_top_candidates(tmp_path):
    ranker = FakeRanker()
    index = make_index(tmp_path, reranker=RerankService(Settings(rerank_enabled=True), ranker=ranker))
    hits = index.search("pallets/flask", "sessions cookie signed", 3)
    assert hits[0].path == "src/flask/sessions.py"  # the ranker's favorite leads
    assert "rerank" in hits[0].origin
    assert ranker.calls  # the ranker actually ran


def test_rerank_applies_before_diversity_cap(tmp_path):
    ranker = FakeRanker()
    settings_extra = {"search_max_per_file": 1, "rerank_candidates": 20}
    index = make_index(tmp_path, reranker=RerankService(Settings(rerank_enabled=True), ranker=ranker), settings_extra=settings_extra)
    hits = index.search("pallets/flask", "sessions cookie signed", 5)
    paths = [h.path for h in hits]
    assert len(paths) == len(set(paths))  # the per-file cap still holds after reranking


def test_unavailable_reranker_leaves_plain_hybrid(tmp_path):
    index = make_index(tmp_path, reranker=RerankService(Settings(rerank_enabled=False)))
    hits = index.search("pallets/flask", "sessions cookie signed", 3)
    assert hits  # retrieval still works
    assert all("rerank" not in (h.origin or "") for h in hits)


def test_missing_package_degrades_gracefully(tmp_path):
    class BrokenRanker:
        pass  # no rerank method: available stays False only when construction fails

    svc = RerankService(Settings(rerank_enabled=True, rerank_model="definitely-not-a-real-model-xyz"))
    # real lazy load of a bogus model must not raise; it marks the service unavailable
    assert svc.available is False
    index = make_index(tmp_path, reranker=svc)
    assert index.search("pallets/flask", "sessions cookie signed", 3)
