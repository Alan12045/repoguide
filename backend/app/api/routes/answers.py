from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_answer_service, get_explain_service, get_index_service, get_repo_service, get_summary_service
from app.schemas.answers import AnswerResponse, AskRequest, ExplainRequest, ExplainResponse, SummaryResponse
from app.services.answer_service import AnswerService
from app.services.explain_service import ExplainService
from app.services.index_service import IndexService
from app.services.llm_service import LLMError
from app.services.repo_service import RepoService
from app.services.summary_service import SummaryService

router = APIRouter(tags=["answers"])


@router.post("/repos/{owner}/{name}/ask", response_model=AnswerResponse)
async def ask(
    owner: str,
    name: str,
    body: AskRequest,
    answers: AnswerService = Depends(get_answer_service),
    index: IndexService = Depends(get_index_service),
) -> AnswerResponse:
    """Answer a question about the repo, with numbered citations into the indexed chunks."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    try:
        return await answers.answer(full_name, body.question, body.k)
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.post("/repos/{owner}/{name}/explain", response_model=ExplainResponse)
async def explain(
    owner: str,
    name: str,
    body: ExplainRequest,
    explains: ExplainService = Depends(get_explain_service),
    index: IndexService = Depends(get_index_service),
) -> ExplainResponse:
    """Explain one file or folder from its own indexed chunks, with numbered citations."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    try:
        return await explains.explain(full_name, body.path, body.kind)
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.post("/repos/{owner}/{name}/summary", response_model=SummaryResponse)
async def create_summary(
    owner: str,
    name: str,
    summaries: SummaryService = Depends(get_summary_service),
    repos: RepoService = Depends(get_repo_service),
) -> SummaryResponse:
    """Write a fresh LLM summary of the repo and cache it."""
    full_name = f"{owner}/{name}"
    if repos.get(owner, name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' is not in the store - clone it first")
    try:
        return await summaries.summarize(full_name)
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.get("/repos/{owner}/{name}/summary", response_model=SummaryResponse)
def get_summary(owner: str, name: str, summaries: SummaryService = Depends(get_summary_service)) -> SummaryResponse:
    cached = summaries.get_cached(f"{owner}/{name}")
    if cached is None:
        raise HTTPException(status_code=404, detail=f"no summary yet - POST /repos/{owner}/{name}/summary first")
    return cached
