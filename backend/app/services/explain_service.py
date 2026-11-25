"""Explains a single file or folder from its own indexed chunks, with citations."""
from collections import Counter

from app.core.config import Settings
from app.schemas.answers import Citation, ExplainResponse
from app.services import prompts
from app.services.index_service import IndexService
from app.services.llm_service import LLMService


class ExplainService:
    def __init__(self, settings: Settings, index: IndexService, llm: LLMService) -> None:
        self._s = settings
        self._index = index
        self._llm = llm

    async def explain(self, full_name: str, path: str, kind: str) -> ExplainResponse:
        hits = self._index.chunks_for_path(full_name, path, prefix=(kind == "folder"))
        if not hits:
            # Nothing indexed under this path (binary file, skipped dir, unknown path):
            # say so plainly instead of letting the LLM talk about a file it cannot see.
            return ExplainResponse(
                full_name=full_name,
                path=path,
                kind=kind,
                answer=prompts.EXPLAIN_NOT_INDEXED,
                citations=[],
                provider=self._llm.provider,
                model=self._llm.model,
                grounded=False,
            )
        picked = self._pick(hits)
        chunk_text = "\n\n".join(
            prompts.CHUNK_BLOCK.format(
                i=i + 1,
                path=h.path,
                start=h.start_line,
                end=h.end_line,
                kind=h.kind,
                symbol=f" {h.symbol}" if h.symbol else "",
                text=h.text,
            )
            for i, h in enumerate(picked)
        )
        template = prompts.EXPLAIN_FOLDER_TEMPLATE if kind == "folder" else prompts.EXPLAIN_FILE_TEMPLATE
        prompt = template.format(repo=full_name, path=path, chunks=chunk_text)
        answer = await self._llm.generate(prompt, max_tokens=self._s.llm_max_answer_tokens)
        citations = [
            Citation(
                index=i + 1,
                path=h.path,
                start_line=h.start_line,
                end_line=h.end_line,
                kind=h.kind,
                symbol=h.symbol,
                score=h.score,
            )
            for i, h in enumerate(picked)
        ]
        return ExplainResponse(
            full_name=full_name,
            path=path,
            kind=kind,
            answer=answer,
            citations=citations,
            provider=self._llm.provider,
            model=self._llm.model,
        )

    def _pick(self, hits):
        """Definitions first, then spread across files: for a folder, one big file must not
        crowd out its siblings; for a single file the per-file cap never binds."""
        ordered = sorted(hits, key=lambda h: (h.path, 0 if h.symbol else 1, h.start_line))
        per_file: Counter = Counter()
        picked = []
        for hit in ordered:
            if per_file[hit.path] >= self._s.explain_max_per_file:
                continue
            per_file[hit.path] += 1
            picked.append(hit)
            if len(picked) >= self._s.explain_max_chunks:
                break
        return picked
