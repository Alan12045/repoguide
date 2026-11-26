"""Explains a single file or folder from its own indexed chunks, with citations."""
import re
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

    async def explain(self, full_name: str, path: str, kind: str, style: str = "normal") -> ExplainResponse:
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
        folder_context = self._folder_context(full_name, path) if kind == "folder" else None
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
        if kind == "folder":
            prompt = prompts.EXPLAIN_FOLDER_TEMPLATE.format(
                repo=full_name,
                path=path,
                file_list=folder_context["file_list"],
                references=folder_context["references"],
                chunks=chunk_text,
            )
        else:
            prompt = prompts.EXPLAIN_FILE_TEMPLATE.format(repo=full_name, path=path, chunks=chunk_text)
        if style == "beginner":
            prompt += prompts.BEGINNER_NOTE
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

    # Lines that count as "the rest of the code uses this folder" across languages.
    _IMPORT_HINTS = ("import", "from", "require", "include", "use ", "using ", "package ")

    def _folder_context(self, full_name: str, path: str) -> dict:
        """The folder's file list plus the files elsewhere that reference it (import lines
        naming the folder's module), so the LLM can say why it matters and how it connects."""
        all_hits = self._index.chunks_for_path(full_name, "", prefix=True)
        inside = sorted({h.path for h in all_hits if h.path.startswith(path.rstrip("/") + "/")})
        listed = inside[: self._s.explain_folder_list_files]
        if len(inside) > len(listed):
            listed.append(f"… and {len(inside) - len(listed)} more")
        file_list = "\n".join(f"- {p}" for p in listed) or "- (none)"

        basename = path.rstrip("/").rsplit("/", 1)[-1].replace("-", "_").lower()
        refs: Counter = Counter()
        if basename:
            pattern = re.compile(r"(?<![\w])" + re.escape(basename) + r"(?![\w])")
            for hit in all_hits:
                if hit.path.startswith(path.rstrip("/") + "/"):
                    continue
                for line in hit.text.splitlines():
                    stripped = line.strip().lower()
                    if any(hint in stripped for hint in self._IMPORT_HINTS) and pattern.search(stripped):
                        refs[hit.path] += 1
                        break  # one hit per chunk is enough signal
        top = refs.most_common(self._s.explain_folder_max_references)
        references = "\n".join(f"- {p} ({n} chunk{'s' if n != 1 else ''})" for p, n in top) or "- (none found)"
        return {"file_list": file_list, "references": references}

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
