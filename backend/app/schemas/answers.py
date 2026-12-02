from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, examples=["how are URLs routed to view functions"])
    k: int | None = Field(default=None, ge=1, le=50)
    # "beginner" rewrites the answer in plain, jargon-free language.
    style: Literal["normal", "beginner"] = "normal"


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
    style: Literal["normal", "beginner"] = "normal"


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


class MapFolder(BaseModel):
    path: str
    purpose: str
    file_count: int


class MapResponse(BaseModel):
    full_name: str
    folders: list[MapFolder]
    generated_at: datetime
    provider: str
    model: str
    cached: bool


class MapRequest(BaseModel):
    style: Literal["normal", "beginner"] = "normal"

class SimilarRepo(BaseModel):
    full_name: str
    description: str = ""
    stars: int = 0
    language: str = ""
    shared_topics: list[str] = []
    similarity: float = 0.0
    reason: str = ""


class SimilarResponse(BaseModel):
    full_name: str
    similar: list[SimilarRepo]
    generated_at: str
    provider: str
    model: str
    cached: bool = False


class ImpactRequest(BaseModel):
    path: str = Field(min_length=1, examples=["src/flask/sessions.py"])
    style: Literal["normal", "beginner"] = "normal"


class ImpactResponse(BaseModel):
    full_name: str
    path: str
    # Files this file imports (resolved to repo paths).
    uses: list[str]
    # Files that import this file.
    used_by: list[str]
    # Indirect dependents: everything that transitively imports it, breadth-first.
    blast_radius: int
    blast_sample: list[str]
    summary: str
    style: str = "normal"
    generated_at: datetime
    provider: str
    model: str
    cached: bool = False


class StoryRequest(BaseModel):
    style: Literal["normal", "beginner"] = "normal"
    # Optional per-request token so private repos can deepen their shallow clone.
    github_token: str | None = None


class StoryChapter(BaseModel):
    title: str
    start: str
    end: str
    commits: int
    authors: list[str]
    summary: str


class StoryResponse(BaseModel):
    full_name: str
    total_commits: int
    contributors: int
    first_commit: str
    last_commit: str
    truncated: bool = False
    chapters: list[StoryChapter]
    style: str = "normal"
    generated_at: datetime
    provider: str
    model: str
    cached: bool = False


class FeedbackRequest(BaseModel):
    question: str = Field(min_length=1)
    answer: str = ""  # the answer text being rated; stored truncated
    rating: Literal["up", "down"]
    style: Literal["normal", "beginner"] = "normal"


class FeedbackResponse(BaseModel):
    recorded: bool
