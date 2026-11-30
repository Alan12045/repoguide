from fastapi import Request

from app.services.answer_service import AnswerService
from app.services.explain_service import ExplainService
from app.services.health_service import HealthService
from app.services.impact_service import ImpactService
from app.services.index_service import IndexService
from app.services.llm_service import LLMService
from app.services.map_service import MapService
from app.services.repo_service import RepoService
from app.services.similar_service import SimilarService
from app.services.story_service import StoryService
from app.services.summary_service import SummaryService


def get_health_service(request: Request) -> HealthService:
    """Services live on app.state so tests and later features can swap them."""
    return request.app.state.health_service


def get_repo_service(request: Request) -> RepoService:
    return request.app.state.repo_service


def get_index_service(request: Request) -> IndexService:
    return request.app.state.index_service


def get_llm_service(request: Request) -> LLMService:
    return request.app.state.llm_service


def get_answer_service(request: Request) -> AnswerService:
    return request.app.state.answer_service


def get_summary_service(request: Request) -> SummaryService:
    return request.app.state.summary_service


def get_explain_service(request: Request) -> ExplainService:
    return request.app.state.explain_service


def get_map_service(request: Request) -> MapService:
    return request.app.state.map_service


def get_similar_service(request: Request) -> SimilarService:
    return request.app.state.similar_service


def get_impact_service(request: Request) -> ImpactService:
    return request.app.state.impact_service


def get_story_service(request: Request) -> StoryService:
    return request.app.state.story_service
