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

    async def answer(self, full_name: str, question: str, k: int | None, style: str = "normal") -> AnswerResponse:
        hits, diag = self._index.search_scored(full_name, question, k or self._s.answer_chunk_k)
        if not self._covered(diag):
            # The honesty gate: the question does not match this repo's code or docs well
            # enough, so decline instead of letting the LLM guess.
            return AnswerResponse(
                full_name=full_name,
                question=question,
                answer=prompts.HONEST_REFUSAL,
                citations=[],
                provider=self._llm.provider,
                model=self._llm.model,
                grounded=False,
            )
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

    def _covered(self, diag: dict) -> bool:
        """Covered when either retrieval half is confident: a strong vector match or a strong
        keyword match (exact identifiers the embedding may not capture)."""
        return (diag["max_vector"] is not None and diag["max_vector"] >= self._s.answer_min_vector) or (
            diag["max_keyword"] is not None and diag["max_keyword"] >= self._s.answer_min_keyword
        )
