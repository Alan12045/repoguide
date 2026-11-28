"""Optional local cross-encoder reranker (FlashRank) over the hybrid retrieval candidates.

The reranker is a small ONNX model (~22MB, no API key) that scores query-passage pairs
far more precisely than embedding similarity alone. It re-orders only the top
candidates the hybrid pass already found - recall still comes from vector + BM25.
The ranker object is injectable so tests never download a model; when the package or
model is missing the service reports itself unavailable and retrieval runs as before."""
import logging
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger(__name__)


class Ranker(Protocol):
    """What the service needs from a ranker: aligned relevance scores for passages."""

    def rerank(self, query: str, passages: list[str]) -> list[float]: ...


class _FlashRankAdapter:
    """Adapts FlashRank's request/response API onto the simple Ranker protocol."""

    def __init__(self, model: str) -> None:
        from flashrank import Ranker as FlashRanker

        self._ranker = FlashRanker(model_name=model)

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        from flashrank import RerankRequest

        results = self._ranker.rerank(
            RerankRequest(query=query, passages=[{"id": i, "text": text} for i, text in enumerate(passages)])
        )
        scores = [0.0] * len(passages)
        for item in results:
            scores[item["id"]] = float(item["score"])
        return scores


class RerankService:
    def __init__(self, settings: Settings, ranker: Ranker | None = None) -> None:
        self._s = settings
        self._ranker = ranker
        self._tried = ranker is not None

    @property
    def available(self) -> bool:
        if not self._s.rerank_enabled:
            return False
        if self._ranker is None and not self._tried:
            self._tried = True
            try:
                self._ranker = _FlashRankAdapter(self._s.rerank_model)
            except Exception as err:  # missing package or undownloadable model: degrade
                logger.warning("reranker unavailable, retrieval continues without it: %s", err)
        return self._ranker is not None

    def rerank(self, query: str, hits: list) -> None:
        """Re-score hits in place by cross-encoder relevance (caller re-sorts)."""
        passages = [f"{h.path}\n{h.text}"[: self._s.rerank_passage_chars] for h in hits]
        scores = self._ranker.rerank(query, passages)
        for hit, score in zip(hits, scores):
            hit.score = round(score, 4)
