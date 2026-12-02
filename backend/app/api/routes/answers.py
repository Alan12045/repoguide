from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import (
    RepoSegment,
    get_answer_service,
    get_feedback_service,
    get_impact_service,
    get_explain_service,
    get_index_service,
    get_map_service,
    get_repo_service,
    get_similar_service,
    get_story_service,
    get_summary_service,
)
from app.schemas.answers import (
    AnswerResponse,
    AskRequest,
    ExplainRequest,
    ExplainResponse,
    FeedbackRequest,
    FeedbackResponse,
    ImpactRequest,
    ImpactResponse,
    MapRequest,
    MapResponse,
    SimilarResponse,
    StoryRequest,
    StoryResponse,
    SummaryResponse,
)
from app.services.answer_service import AnswerService
from app.services.explain_service import ExplainService
from app.services.impact_service import ImpactService
from app.services.index_service import IndexService
from app.services.feedback_service import FeedbackService
from app.services.map_service import MapService
from app.services.similar_service import SimilarError, SimilarService
from app.services.llm_service import LLMError
from app.services.repo_service import RepoService
from app.services.story_service import StoryError, StoryService
from app.services.summary_service import SummaryService

router = APIRouter(tags=["answers"])


@router.post("/repos/{owner}/{name}/ask", response_model=AnswerResponse)
async def ask(
    owner: RepoSegment,
    name: RepoSegment,
    body: AskRequest,
    answers: AnswerService = Depends(get_answer_service),
    index: IndexService = Depends(get_index_service),
) -> AnswerResponse:
    """Answer a question about the repo, with numbered citations into the indexed chunks."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    try:
        return await answers.answer(full_name, body.question, body.k, body.style)
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.post("/repos/{owner}/{name}/explain", response_model=ExplainResponse)
async def explain(
    owner: RepoSegment,
    name: RepoSegment,
    body: ExplainRequest,
    explains: ExplainService = Depends(get_explain_service),
    index: IndexService = Depends(get_index_service),
) -> ExplainResponse:
    """Explain one file or folder from its own indexed chunks, with numbered citations."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    try:
        return await explains.explain(full_name, body.path, body.kind, body.style)
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.post("/repos/{owner}/{name}/map", response_model=MapResponse)
async def build_map(
    owner: RepoSegment,
    name: RepoSegment,
    body: MapRequest | None = None,
    maps: MapService = Depends(get_map_service),
    index: IndexService = Depends(get_index_service),
) -> MapResponse:
    """Write one grounded purpose line per top-level folder and cache the map."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    try:
        return await maps.build(full_name, (body.style if body else "normal"))
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.get("/repos/{owner}/{name}/map", response_model=MapResponse)
def get_map(owner: RepoSegment, name: RepoSegment, maps: MapService = Depends(get_map_service)) -> MapResponse:
    cached = maps.get_cached(f"{owner}/{name}")
    if cached is None:
        raise HTTPException(status_code=404, detail=f"no map yet - POST /repos/{owner}/{name}/map first")
    return cached


@router.post("/repos/{owner}/{name}/impact", response_model=ImpactResponse)
async def build_impact(
    owner: RepoSegment,
    name: RepoSegment,
    body: ImpactRequest,
    impacts: ImpactService = Depends(get_impact_service),
    index: IndexService = Depends(get_index_service),
) -> ImpactResponse:
    """Show what a file uses, what uses it, and its blast radius if it changes.

    Builds the repo's import graph from the indexed chunks, resolves this file's
    dependencies and dependents, and asks the LLM for a grounded plain-language
    impact summary. Cached per file."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    try:
        return await impacts.build(full_name, body.path, body.style)
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.get("/repos/{owner}/{name}/impact", response_model=ImpactResponse)
def get_impact(
    owner: RepoSegment, name: RepoSegment, path: str, style: str = "normal", impacts: ImpactService = Depends(get_impact_service)
) -> ImpactResponse:
    cached = impacts.get_cached(f"{owner}/{name}", path, style)
    if cached is None:
        raise HTTPException(status_code=404, detail=f"no impact yet for '{path}' - POST /repos/{owner}/{name}/impact first")
    return cached


@router.post("/repos/{owner}/{name}/story", response_model=StoryResponse)
async def build_story(
    owner: RepoSegment,
    name: RepoSegment,
    body: StoryRequest | None = None,
    stories: StoryService = Depends(get_story_service),
    repos: RepoService = Depends(get_repo_service),
) -> StoryResponse:
    """Tell the repo's commit story: chapters of its history, each named and narrated
    from its own commits. The clone is deepened for history on first call; cached per style."""
    full_name = f"{owner}/{name}"
    if repos.get(owner, name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' is not in the store - clone it first")
    try:
        return await stories.build(
            full_name,
            (body.style if body else "normal"),
            token=(body.github_token if body else None),
        )
    except StoryError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.get("/repos/{owner}/{name}/story", response_model=StoryResponse)
def get_story(owner: RepoSegment, name: RepoSegment, style: str = "normal", stories: StoryService = Depends(get_story_service)) -> StoryResponse:
    cached = stories.get_cached(f"{owner}/{name}", style)
    if cached is None:
        raise HTTPException(status_code=404, detail=f"no story yet - POST /repos/{owner}/{name}/story first")
    return cached


@router.post("/repos/{owner}/{name}/summary", response_model=SummaryResponse)
async def create_summary(
    owner: RepoSegment,
    name: RepoSegment,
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
def get_summary(owner: RepoSegment, name: RepoSegment, summaries: SummaryService = Depends(get_summary_service)) -> SummaryResponse:
    cached = summaries.get_cached(f"{owner}/{name}")
    if cached is None:
        raise HTTPException(status_code=404, detail=f"no summary yet - POST /repos/{owner}/{name}/summary first")
    return cached


@router.post("/repos/{owner}/{name}/similar", response_model=SimilarResponse)
async def build_similar(
    owner: RepoSegment,
    name: RepoSegment,
    body: MapRequest | None = None,
    similars: SimilarService = Depends(get_similar_service),
) -> SimilarResponse:
    """Find repos related to this one on GitHub and give one grounded reason each is
    worth a look. No index needed - it works from GitHub metadata alone."""
    try:
        return await similars.build(f"{owner}/{name}", (body.style if body else "normal"))
    except LLMError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))
    except SimilarError as err:
        raise HTTPException(status_code=err.status_code, detail=str(err))


@router.get("/repos/{owner}/{name}/similar", response_model=SimilarResponse)
def get_similar(owner: RepoSegment, name: RepoSegment, similars: SimilarService = Depends(get_similar_service)) -> SimilarResponse:
    cached = similars.get_cached(f"{owner}/{name}")
    if cached is None:
        raise HTTPException(status_code=404, detail=f"no similar repos yet - POST /repos/{owner}/{name}/similar first")
    return cached


@router.post("/repos/{owner}/{name}/feedback", response_model=FeedbackResponse)
def feedback(
    owner: RepoSegment,
    name: RepoSegment,
    body: FeedbackRequest,
    feedbacks: FeedbackService = Depends(get_feedback_service),
    index: IndexService = Depends(get_index_service),
) -> FeedbackResponse:
    """Record a thumbs up/down on an answer. Stored as a JSON line for later review."""
    full_name = f"{owner}/{name}"
    if index.get_status(full_name) is None:
        raise HTTPException(status_code=404, detail=f"'{full_name}' has not been indexed yet")
    feedbacks.record(full_name, body.question, body.answer, body.rating, body.style)
    return FeedbackResponse(recorded=True)
