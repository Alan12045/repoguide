import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import RepoSegment, get_index_service, get_repo_service
from app.schemas.indexing import IndexStatus, SearchRequest, SearchResponse
from app.services.index_service import IndexBusyError, IndexService
from app.services.repo_service import RepoService

router = APIRouter(tags=["indexing"])


def _clone_root(repos: RepoService, full_name: str) -> Path:
    if repos.get(*full_name.split("/")) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' is not in the store - clone it first")
    return repos.clone_root(full_name)


@router.post("/repos/{owner}/{name}/index", response_model=IndexStatus)
async def index_repo(
    owner: RepoSegment,
    name: RepoSegment,
    repos: RepoService = Depends(get_repo_service),
    index: IndexService = Depends(get_index_service),
) -> IndexStatus:
    """Parse the cloned repo with tree-sitter and embed its chunks into Chroma."""
    full_name = f"{owner}/{name}"
    root = _clone_root(repos, full_name)
    try:
        return await asyncio.to_thread(index.index_repo, full_name, root)
    except IndexBusyError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.get("/repos/{owner}/{name}/index", response_model=IndexStatus)
def index_status(owner: RepoSegment, name: RepoSegment, index: IndexService = Depends(get_index_service)) -> IndexStatus:
    status = index.get_status(f"{owner}/{name}")
    if status is None:
        raise HTTPException(status_code=404, detail=f"'{owner}/{name}' has not been indexed yet")
    return status


@router.post("/repos/{owner}/{name}/search", response_model=SearchResponse)
def search_repo(
    owner: RepoSegment,
    name: RepoSegment,
    body: SearchRequest,
    index: IndexService = Depends(get_index_service),
) -> SearchResponse:
    """Semantic search over the indexed chunks - the retrieval half of future answers."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    return SearchResponse(full_name=full_name, query=body.query, hits=index.search(full_name, body.query, body.k))
