"""Answers questions about an indexed repo with numbered citations into its chunks."""
from app.core.config import Settings
from app.schemas.answers import AnswerResponse, Citation
from app.services import prompts
from app.services.index_service import IndexService
from app.services.llm_service import LLMService


class AnswerService:
    def __init__(self, settings: Settings, index: IndexService, llm: LLMService) -> None:
        self._s = settings
        self._index = index
        self._llm = llm

    async def answer(self, full_name: str, question: str, k: int | None) -> AnswerResponse:
        hits = self._index.search(full_name, question, k or self._s.answer_chunk_k)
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
            for i, h in enumerate(hits)
        )
        prompt = prompts.ANSWER_TEMPLATE.format(repo=full_name, question=question, chunks=chunk_text)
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
            for i, h in enumerate(hits)
        ]
        return AnswerResponse(
            full_name=full_name,
            question=question,
            answer=answer,
            citations=citations,
            provider=self._llm.provider,
            model=self._llm.model,
        )
