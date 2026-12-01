"""Embeds parsed chunks into a per-repo Chroma collection and tracks index status."""
import threading
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import chromadb

from app.core.config import Settings
from app.schemas.indexing import IndexStatus, SearchHit
from app.services.keyword_service import BM25, content_tokens, tokenize
from app.services.parser_service import ParserService


class IndexBusyError(Exception):
    """A second index run for the same repo while one is already working."""

    status_code = 409


class IndexService:
    """One Chroma collection per repo. The embedding function is injectable so tests never
    download a model; production uses Chroma's default local MiniLM (no API key needed)."""

    def __init__(self, settings: Settings, parser: ParserService, embedding_function=None, reranker=None) -> None:
        self._s = settings
        self._parser = parser
        self._client = chromadb.PersistentClient(path=settings.chroma_dir)
        self._ef = embedding_function
        self._reranker = reranker  # optional RerankService; None or unavailable = plain hybrid
        self._status_path = Path(settings.chroma_dir) / "status.json"
        # BM25 index per repo, rebuilt lazily and invalidated when the collection changes.
        self._bm25_cache: dict[str, tuple[int, BM25, list[str], dict[str, tuple[str, dict]]]] = {}
        # Repos with an index run in flight; two concurrent runs would corrupt the collection.
        self._indexing: set[str] = set()
        self._indexing_lock = threading.Lock()

    @staticmethod
    def _collection_name(full_name: str) -> str:
        return "repo-" + re.sub(r"[^a-z0-9-]+", "-", full_name.lower().replace("/", "-")).strip("-")

    def index_repo(self, full_name: str, root: Path) -> IndexStatus:
        with self._indexing_lock:
            if full_name in self._indexing:
                raise IndexBusyError(f"'{full_name}' is already being indexed - wait for that run to finish")
            self._indexing.add(full_name)
        try:
            return self._index_repo(full_name, root)
        finally:
            with self._indexing_lock:
                self._indexing.discard(full_name)

    def _index_repo(self, full_name: str, root: Path) -> IndexStatus:
        chunks = self._parser.parse_repo(root)
        name = self._collection_name(full_name)
        if name in [c.name for c in self._client.list_collections()]:
            self._client.delete_collection(name)  # re-indexing replaces the collection
        collection = self._client.get_or_create_collection(
            name, embedding_function=self._ef, metadata={"hnsw:space": "cosine"}
        )
        batch = 256
        for i in range(0, len(chunks), batch):
            part = chunks[i : i + batch]
            collection.add(
                ids=[f"{c.path}:{c.start_line}-{c.end_line}#{i + j}" for j, c in enumerate(part)],
                documents=[c.text for c in part],
                metadatas=[
                    {
                        "path": c.path,
                        "start_line": c.start_line,
                        "end_line": c.end_line,
                        "kind": c.kind,
                        "symbol": c.symbol or "",
                        "language": c.language,
                    }
                    for c in part
                ],
            )
        status = IndexStatus(
            full_name=full_name,
            indexed=True,
            indexed_at=datetime.now(timezone.utc),
            file_count=len({c.path for c in chunks}),
            chunk_count=len(chunks),
            by_language=dict(Counter(c.language for c in chunks)),
        )
        statuses = self._read_statuses()
        statuses[full_name] = status.model_dump(mode="json")
        self._write_statuses(statuses)
        self._bm25_cache.pop(full_name, None)
        return status

    def get_status(self, full_name: str) -> IndexStatus | None:
        entry = self._read_statuses().get(full_name)
        return IndexStatus(**entry) if entry else None

    def search(self, full_name: str, query: str, k: int | None = None) -> list[SearchHit]:
        hits, _diag = self.search_scored(full_name, query, k)
        return hits

    def search_scored(self, full_name: str, query: str, k: int | None = None) -> tuple[list[SearchHit], dict]:
        """Hybrid search: vector similarity fused with BM25 keyword ranking (reciprocal rank
        fusion). Returns the hits plus diagnostics for the honesty gate: the best vector
        similarity and best BM25 score seen among the candidates."""
        s = self._s
        k = k or s.search_default_k
        collection = self._client.get_collection(self._collection_name(full_name), embedding_function=self._ef)
        n_candidates = k * s.search_candidate_mult if s.search_hybrid else k
        result = collection.query(query_texts=[query], n_results=n_candidates, include=["documents", "metadatas", "distances"])

        def to_hit(doc: str, meta: dict, score: float, origin: str | None) -> SearchHit:
            return SearchHit(
                path=meta["path"],
                start_line=meta["start_line"],
                end_line=meta["end_line"],
                kind=meta["kind"],
                symbol=meta["symbol"] or None,
                language=meta["language"],
                score=round(score, 4),
                text=doc,
                origin=origin,
            )

        vector_hits = [
            (hid, to_hit(doc, meta, 1 - dist, "vector" if s.search_hybrid else None), 1 - dist)
            for hid, doc, meta, dist in zip(
                result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
            )
        ]
        diag = {
            "max_vector": max((sim for _id, _h, sim in vector_hits), default=None),
            "max_keyword": None,
        }
        if not s.search_hybrid:
            return [h for _id, h, _sim in vector_hits], diag

        bm25, ids, docs = self._bm25_for(full_name, collection)
        lex_scores = bm25.scores(tokenize(query)) if ids else []
        keyword_ranked = sorted(range(len(ids)), key=lambda i: lex_scores[i], reverse=True)
        # The gate signal uses content terms only: off-topic questions full of common words
        # must not look covered just because "what" and "the" appear in every chunk.
        content = content_tokens(query)
        diag["max_keyword"] = max(bm25.scores(content), default=None) if content else None

        fused: dict[str, dict] = {}
        for rank, (hid, hit, sim) in enumerate(vector_hits):
            entry = fused.setdefault(hid, {"hit": hit, "rrf": 0.0, "origin": set()})
            entry["rrf"] += s.hybrid_vector_weight / (s.rrf_k + rank + 1)
            entry["origin"].add("vector")
        for rank, i in enumerate(keyword_ranked[:n_candidates]):
            if lex_scores[i] <= 0:
                break
            hid = ids[i]
            doc, meta = docs[hid]
            entry = fused.setdefault(hid, {"hit": to_hit(doc, meta, 0.0, None), "rrf": 0.0, "origin": set()})
            entry["rrf"] += s.hybrid_keyword_weight / (s.rrf_k + rank + 1)
            entry["origin"].add("keyword")

        ordered = sorted(fused.values(), key=lambda e: e["rrf"], reverse=True)
        if self._reranker and self._reranker.available and ordered:
            # Cross-encoder pass over the top candidates: recall came from vector+BM25,
            # precision now comes from the reranker - blended with the fused rank so neither
            # signal alone can bury a good chunk. The diversity cap still applies after.
            head = ordered[: s.rerank_candidates]
            max_rrf = head[0]["rrf"] or 1.0
            self._reranker.rerank(query, [e["hit"] for e in head])
            w = s.rerank_blend_weight
            for entry in head:
                entry["rrf"] = (1 - w) * (entry["rrf"] / max_rrf) + w * entry["hit"].score
                entry["origin"].add("rerank")
            ordered = sorted(head, key=lambda e: e["rrf"], reverse=True) + ordered[s.rerank_candidates :]
        per_file: Counter = Counter()
        hits = []
        for entry in ordered:
            hit = entry["hit"]
            if per_file[hit.path] >= s.search_max_per_file:
                continue
            per_file[hit.path] += 1
            hit.score = round(entry["rrf"], 4)
            hit.origin = "+".join(sorted(entry["origin"]))
            hits.append(hit)
            if len(hits) >= k:
                break
        return hits, diag

    def _bm25_for(self, full_name: str, collection) -> tuple[BM25, list[str], dict]:
        """Lazily build (and cache) the BM25 index over the repo's chunks."""
        count = collection.count()
        cached = self._bm25_cache.get(full_name)
        if cached and cached[0] == count:
            return cached[1], cached[2], cached[3]
        data = collection.get(include=["documents", "metadatas"])
        ids = data["ids"]
        docs = {hid: (doc, meta) for hid, doc, meta in zip(ids, data["documents"], data["metadatas"])}
        bm25 = BM25([tokenize(f"{meta['path']} {meta['symbol']} {doc}") for doc, meta in docs.values()])
        self._bm25_cache[full_name] = (count, bm25, ids, docs)
        return bm25, ids, docs

    def chunks_for_path(self, full_name: str, path: str, *, prefix: bool = False) -> list[SearchHit]:
        """All indexed chunks for one file (exact path) or a folder (path prefix), ordered by
        path and line number. Powers the explain flow; no similarity ranking involved."""
        collection = self._client.get_collection(self._collection_name(full_name), embedding_function=self._ef)
        if prefix:
            data = collection.get(include=["documents", "metadatas"])
            wanted = path.rstrip("/")
            wanted = wanted + "/" if wanted else ""  # "" matches every path
            rows = [
                (doc, meta)
                for doc, meta in zip(data["documents"], data["metadatas"])
                if meta["path"].startswith(wanted)
            ]
        else:
            data = collection.get(where={"path": path}, include=["documents", "metadatas"])
            rows = list(zip(data["documents"], data["metadatas"]))
        rows.sort(key=lambda row: (row[1]["path"], row[1]["start_line"]))
        return [
            SearchHit(
                path=meta["path"],
                start_line=meta["start_line"],
                end_line=meta["end_line"],
                kind=meta["kind"],
                symbol=meta["symbol"] or None,
                language=meta["language"],
                score=0.0,
                text=doc,
                origin=None,
            )
            for doc, meta in rows
        ]

    def sample_symbols(self, full_name: str, limit: int) -> list[str]:
        """A deduped sample of 'symbol (path)' entries, for grounding the repo summary."""
        collection = self._client.get_collection(self._collection_name(full_name), embedding_function=self._ef)
        metadatas = collection.get(limit=200, include=["metadatas"])["metadatas"]
        seen: list[str] = []
        for meta in metadatas:
            if meta["symbol"]:
                entry = f"{meta['symbol']} ({meta['path']})"
                if entry not in seen:
                    seen.append(entry)
            if len(seen) >= limit:
                break
        return seen

    def _read_statuses(self) -> dict:
        if not self._status_path.exists():
            return {}
        return json.loads(self._status_path.read_text())

    def _write_statuses(self, statuses: dict) -> None:
        self._status_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._status_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(statuses, indent=2))
        tmp.replace(self._status_path)
