"""Similar repos: discover related projects on GitHub and give one grounded reason
each is worth a look. Metadata and search go through an injectable client so tests
never touch the network (same pattern as the git runner); the embedding function is
injectable too, so tests never download a model."""
import asyncio
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

import httpx

from app.core.config import Settings
from app.schemas.answers import SimilarRepo, SimilarResponse
from app.services import prompts
from app.services.llm_service import LLMService


class SimilarError(Exception):
    """Maps onto the HTTP surface like CloneError."""

    status_code = 502


# full_name -> {"description": str, "language": str, "topics": [str]}
MetaFetcher = Callable[[str], Awaitable[dict]]
# search query, per_page -> [{"full_name", "description", "stars", "language", "topics"}]
RepoSearcher = Callable[[str, int], Awaitable[list[dict]]]


def _headers(settings: Settings) -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


def make_meta_fetcher(settings: Settings) -> MetaFetcher:
    async def fetch(full_name: str) -> dict:
        url = f"{settings.github_api_base}/repos/{full_name}"
        async with httpx.AsyncClient(timeout=settings.similar_timeout_s, headers=_headers(settings)) as client:
            res = await client.get(url)
        if res.status_code != 200:
            raise SimilarError(f"GitHub metadata lookup failed for {full_name} (HTTP {res.status_code})")
        data = res.json()
        return {
            "description": data.get("description") or "",
            "language": data.get("language") or "",
            "topics": data.get("topics") or [],
        }

    return fetch


def make_repo_searcher(settings: Settings) -> RepoSearcher:
    async def search(query: str, per_page: int) -> list[dict]:
        url = f"{settings.github_api_base}/search/repositories"
        params = {"q": query, "sort": "stars", "order": "desc", "per_page": str(per_page)}
        async with httpx.AsyncClient(timeout=settings.similar_timeout_s, headers=_headers(settings)) as client:
            res = await client.get(url, params=params)
        if res.status_code != 200:
            raise SimilarError(f"GitHub repository search failed (HTTP {res.status_code})")
        items = res.json().get("items") or []
        return [
            {
                "full_name": item.get("full_name") or "",
                "description": item.get("description") or "",
                "stars": int(item.get("stargazers_count") or 0),
                "language": item.get("language") or "",
                "topics": item.get("topics") or [],
            }
            for item in items
            if item.get("full_name")
        ]

    return search


class SimilarService:
    """Finds repos related to one the user is viewing: query GitHub search by shared
    topics/language, then one LLM call writes a grounded 'why it is worth a look' line
    per result (falling back to the repo's own description). Results cache on disk."""

    def __init__(
        self,
        settings: Settings,
        llm: LLMService,
        meta_fetcher: MetaFetcher | None = None,
        searcher: RepoSearcher | None = None,
        embedding_function=None,
    ) -> None:
        self._s = settings
        self._llm = llm
        self._fetch_meta = meta_fetcher or make_meta_fetcher(settings)
        self._search = searcher or make_repo_searcher(settings)
        self._ef = embedding_function
        self._path = Path(settings.chroma_dir) / "similar.json"

    async def build(self, full_name: str, style: str = "normal") -> SimilarResponse:
        s = self._s
        meta = await self._fetch_meta(full_name)
        topics = [t for t in meta["topics"] if t][:5]
        language = meta["language"]

        candidates = await self._find(full_name, topics, language)
        if not candidates:
            raise SimilarError(f"GitHub search returned no repositories similar to {full_name}")

        for cand in candidates:
            cand["shared_topics"] = [t for t in cand["topics"] if t in topics]
        self._rank(meta, candidates)

        purpose = meta["description"] or ", ".join(topics) or language or full_name
        lines = []
        for cand in candidates:
            shared = f" shared topics: {', '.join(cand['shared_topics'])}." if cand["shared_topics"] else ""
            lines.append(
                f"- {cand['full_name']} ({cand['stars']} stars, {cand['language'] or 'unknown language'}).{shared} "
                f"About: {cand['description'] or 'no description'}"
            )
        prompt = prompts.SIMILAR_TEMPLATE.format(
            repo=full_name,
            purpose=purpose,
            style_note=prompts.BEGINNER_NOTE if style == "beginner" else "",
            candidates="\n".join(lines),
        )
        text = await self._llm.generate(prompt, max_tokens=s.llm_max_summary_tokens)
        reasons = self._parse(text, [c["full_name"] for c in candidates])

        record = {
            "full_name": full_name,
            "similar": [
                {
                    "full_name": c["full_name"],
                    "description": c["description"],
                    "stars": c["stars"],
                    "language": c["language"],
                    "shared_topics": c["shared_topics"],
                    "similarity": c["similarity"],
                    # The repo's own GitHub description is the grounded fallback reason.
                    "reason": reasons.get(c["full_name"]) or c["description"] or "Shares its stack and focus.",
                }
                for c in candidates
            ],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "provider": self._llm.provider,
            "model": self._llm.model,
        }
        all_records = self._read_all()
        all_records[full_name] = record
        self._write_all(all_records)
        return self._to_response(record, cached=False)

    def get_cached(self, full_name: str) -> SimilarResponse | None:
        record = self._read_all().get(full_name)
        return self._to_response(record, cached=True) if record else None

    def _rank(self, meta: dict, candidates: list[dict]) -> None:
        """Order by how close each candidate's topic and project are to the origin repo:
        topic overlap (Jaccard) plus project-purpose similarity (embedding of
        descriptions + topics), with a small language bonus. Stars break ties.
        Sets cand['similarity'] and sorts in place."""
        s = self._s
        origin_text = f"{meta['description']} {' '.join(meta['topics'])}".strip()
        texts = [f"{c['description']} {' '.join(c['topics'])}".strip() for c in candidates]
        vectors = self._embed([origin_text, *texts])
        origin_topics = {t.lower() for t in meta["topics"]}
        origin_lang = meta["language"].lower()
        for cand, vec in zip(candidates, vectors[1:]):
            cand_topics = {t.lower() for t in cand["topics"]}
            union = origin_topics | cand_topics
            jaccard = len(origin_topics & cand_topics) / len(union) if union else 0.0
            lang = 1.0 if origin_lang and cand["language"].lower() == origin_lang else 0.0
            score = (
                s.similar_semantic_weight * _cosine(vectors[0], vec)
                + s.similar_topic_weight * jaccard
                + s.similar_language_weight * lang
            )
            cand["similarity"] = round(max(0.0, min(1.0, score)), 3)
        candidates.sort(key=lambda c: (-c["similarity"], -c["stars"]))

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if self._ef is None:
            # Standalone use without the app's shared model (main.py injects the shared one).
            from app.services.embedding import LazyDefaultEmbedding

            self._ef = LazyDefaultEmbedding()
        return [[float(x) for x in (v.tolist() if hasattr(v, "tolist") else v)] for v in self._ef(texts)]

    async def _find(self, full_name: str, topics: list[str], language: str) -> list[dict]:
        """One search per meaningful topic (plus the language), results merged and ranked
        by stars. Topics naming the repo, its owner or its language are skipped: they
        match tutorials and plugins ABOUT the repo, not projects LIKE it. Falls back to a
        language-only search when topics deliver too little."""
        want = self._s.similar_max_results
        owner, name = full_name.split("/", 1)
        skip = {owner.lower(), name.lower(), language.lower()}
        meaningful = [
            t for t in topics
            if t.lower() not in skip and name.lower() not in t.lower() and t.lower() not in name.lower()
        ]
        queries = [f"topic:{t}" + (f" language:{language}" if language else "") for t in meaningful[:5]]
        if not queries and language:
            queries.append(f"language:{language}")

        merged: dict[str, dict] = {}
        # The per-topic searches are independent: run them concurrently.
        batches = await asyncio.gather(*(self._search(query, want + 5) for query in queries or ["stars:>1000"]))
        for found in batches:
            for cand in found:
                key = cand["full_name"].lower()
                if key != full_name.lower() and key not in merged:
                    merged[key] = cand
        # A bare language search only rescues a sparse topic search - otherwise its
        # mega-star list repos (awesome lists, algorithm collections) swamp the ranking.
        if len(merged) < 3 and language and queries and not queries[-1].startswith("language:"):
            for cand in await self._search(f"language:{language}", want + 5):
                key = cand["full_name"].lower()
                if key != full_name.lower() and key not in merged:
                    merged[key] = cand
        ranked = sorted(merged.values(), key=lambda c: -c["stars"])
        return ranked[:want] if len(ranked) >= 3 else []

    @staticmethod
    def _parse(text: str, names: list[str]) -> dict[str, str]:
        """JSON first, then a tolerant line fallback; unknown names are dropped."""
        lowered = {n.lower(): n for n in names}
        cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
        try:
            data = json.loads(cleaned)
            if isinstance(data, list):
                return {
                    lowered[str(item["full_name"]).lower()]: str(item["reason"]).strip()
                    for item in data
                    if isinstance(item, dict)
                    and str(item.get("full_name", "")).lower() in lowered
                    and item.get("reason")
                }
        except (json.JSONDecodeError, TypeError):
            pass
        reasons: dict[str, str] = {}
        for line in text.splitlines():
            match = re.match(r"^[\s\-*]*(?P<name>[\w.-]+/[\w.-]+)\s*[:：-]\s*(?P<reason>.+)$", line.strip())
            if match and match.group("name").lower() in lowered:
                reasons[lowered[match.group("name").lower()]] = match.group("reason").strip()
        return reasons

    @staticmethod
    def _to_response(record: dict, cached: bool) -> SimilarResponse:
        return SimilarResponse(
            full_name=record["full_name"],
            similar=[SimilarRepo(**r) for r in record["similar"]],
            generated_at=record["generated_at"],
            provider=record["provider"],
            model=record["model"],
            cached=cached,
        )

    def _read_all(self) -> dict:
        if not self._path.exists():
            return {}
        return json.loads(self._path.read_text())

    def _write_all(self, records: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, indent=2))
        tmp.replace(self._path)


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0
