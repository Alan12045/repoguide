"""Embeds parsed chunks into a per-repo Chroma collection and tracks index status."""
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import chromadb

from app.core.config import Settings
from app.schemas.indexing import IndexStatus, SearchHit
from app.services.parser_service import ParserService


class IndexService:
    """One Chroma collection per repo. The embedding function is injectable so tests never
    download a model; production uses Chroma's default local MiniLM (no API key needed)."""

    def __init__(self, settings: Settings, parser: ParserService, embedding_function=None) -> None:
        self._s = settings
        self._parser = parser
        self._client = chromadb.PersistentClient(path=settings.chroma_dir)
        self._ef = embedding_function
        self._status_path = Path(settings.chroma_dir) / "status.json"

    @staticmethod
    def _collection_name(full_name: str) -> str:
        return "repo-" + re.sub(r"[^a-z0-9-]+", "-", full_name.lower().replace("/", "-")).strip("-")

    def index_repo(self, full_name: str, root: Path) -> IndexStatus:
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
        return status

    def get_status(self, full_name: str) -> IndexStatus | None:
        entry = self._read_statuses().get(full_name)
        return IndexStatus(**entry) if entry else None

    def search(self, full_name: str, query: str, k: int | None = None) -> list[SearchHit]:
        collection = self._client.get_collection(self._collection_name(full_name), embedding_function=self._ef)
        result = collection.query(query_texts=[query], n_results=k or self._s.search_default_k)
        hits: list[SearchHit] = []
        for doc, meta, dist in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0]
        ):
            hits.append(
                SearchHit(
                    path=meta["path"],
                    start_line=meta["start_line"],
                    end_line=meta["end_line"],
                    kind=meta["kind"],
                    symbol=meta["symbol"] or None,
                    language=meta["language"],
                    score=round(1 - dist, 4),
                    text=doc,
                )
            )
        return hits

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
