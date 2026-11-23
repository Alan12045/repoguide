from datetime import datetime

from pydantic import BaseModel, Field

# GitHub owner and repo names: letters, digits, dash, dot, underscore.
FULL_NAME_PATTERN = r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$"


class CloneRequest(BaseModel):
    repo: str = Field(pattern=FULL_NAME_PATTERN, examples=["pallets/flask"])
    # Optional token for private repos; used for this clone only and never stored or logged.
    github_token: str | None = None


class RepoInfo(BaseModel):
    full_name: str
    commit_sha: str
    default_branch: str
    cloned_at: datetime
    size_bytes: int
    already_cloned: bool = False  # true only when POST /repos found it in the store


class RepoList(BaseModel):
    repos: list[RepoInfo]
    count: int
