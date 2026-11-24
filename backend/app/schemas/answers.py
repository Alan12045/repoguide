from datetime import datetime

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, examples=["how are URLs routed to view functions"])
    k: int | None = Field(default=None, ge=1, le=50)


class Citation(BaseModel):
    index: int  # matches [n] markers in the answer text
    path: str
    start_line: int
    end_line: int
    kind: str
    symbol: str | None
    score: float


class AnswerResponse(BaseModel):
    full_name: str
    question: str
    answer: str
    citations: list[Citation]
    provider: str
    model: str
    # False when the honesty gate judged the question not covered by the index: the answer
    # is a fixed decline, citations are empty and the LLM was never asked.
    grounded: bool = True


class SummaryResponse(BaseModel):
    full_name: str
    summary: str
    generated_at: datetime
    provider: str
    model: str
    cached: bool
