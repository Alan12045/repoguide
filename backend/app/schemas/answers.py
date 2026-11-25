from datetime import datetime
from typing import Literal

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


class ExplainRequest(BaseModel):
    path: str = Field(min_length=1, examples=["src/flask/app.py"])
    kind: Literal["file", "folder"] = "file"


class ExplainResponse(BaseModel):
    full_name: str
    path: str
    kind: str
    answer: str
    citations: list[Citation]
    provider: str
    model: str
    # False when the path has no indexed chunks (binary file, skipped directory): the answer
    # is a fixed explanation and the LLM was never asked.
    grounded: bool = True
