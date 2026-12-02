from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.deps import RepoSegment, get_repo_service
from app.schemas.repos import CloneRequest, RepoInfo, RepoList
from app.services.repo_service import CloneError, RepoService

router = APIRouter(tags=["repos"])


@router.post("/repos", response_model=RepoInfo, status_code=201)
async def clone_repo(
    body: CloneRequest,
    response: Response,
    service: RepoService = Depends(get_repo_service),
) -> RepoInfo:
    """Shallow-clone a GitHub repo into the local store. Idempotent: 200 if it is already there."""
    try:
        info = await service.clone(body.repo, token=body.github_token)
    except CloneError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))
    response.status_code = 200 if info.already_cloned else 201
    return info


@router.get("/repos", response_model=RepoList)
def list_repos(service: RepoService = Depends(get_repo_service)) -> RepoList:
    """Every repo currently in the local store."""
    return service.list_repos()


@router.get("/repos/{owner}/{name}", response_model=RepoInfo)
def get_repo(owner: RepoSegment, name: RepoSegment, service: RepoService = Depends(get_repo_service)) -> RepoInfo:
    info = service.get(owner, name)
    if info is None:
        raise HTTPException(status_code=404, detail=f"'{owner}/{name}' is not in the store")
    return info
