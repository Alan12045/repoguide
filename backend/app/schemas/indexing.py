from datetime import datetime

from pydantic import BaseModel, Field


class IndexStatus(BaseModel):
    full_name: str
    indexed: bool
    indexed_at: datetime | None
    file_count: int
    chunk_count: int
    by_language: dict[str, int]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, examples=["how are URLs routed"])
    k: int | None = Field(default=None, ge=1, le=50)


class SearchHit(BaseModel):
    path: str
    start_line: int
    end_line: int
    kind: str
    symbol: str | None
    language: str
    score: float
    text: str
    # which retrieval halves found this chunk ("vector", "keyword" or "vector+keyword")
    origin: str | None = None


class SearchResponse(BaseModel):
    full_name: str
    query: str
    hits: list[SearchHit]
