import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.rate_limit import RateLimitMiddleware
from app.api.request_logging import RequestLoggingMiddleware, SecurityHeadersMiddleware
from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.services.answer_service import AnswerService
from app.services.embedding import LazyDefaultEmbedding
from app.services.explain_service import ExplainService
from app.services.feedback_service import FeedbackService
from app.services.health_service import HealthService
from app.services.index_service import IndexService
from app.services.llm_service import LLMService
from app.services.impact_service import ImpactService
from app.services.map_service import MapService
from app.services.similar_service import SimilarService
from app.services.parser_service import ParserService
from app.services.repo_service import RepoService
from app.services.rerank_service import RerankService
from app.services.story_service import StoryService
from app.services.summary_service import SummaryService


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory: builds an app from settings so tests can inject their own."""
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description=settings.app_description,
        docs_url=settings.docs_url,
    )
    app.add_middleware(
        SecurityHeadersMiddleware,
    )
    app.add_middleware(
        RequestLoggingMiddleware,
    )
    app.add_middleware(
        RateLimitMiddleware,
        max_requests=settings.rate_limit_requests,
        window_s=settings.rate_limit_window_s,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_origin_regex=settings.cors_allowed_origin_regex,
        allow_methods=settings.cors_allowed_methods,
        allow_headers=settings.cors_allowed_headers,
    )
    app.state.settings = settings
    app.state.health_service = HealthService(settings)
    app.state.repo_service = RepoService(settings)
    app.state.parser_service = ParserService(settings)
    app.state.rerank_service = RerankService(settings)
    app.state.embedding = LazyDefaultEmbedding()  # one MiniLM load shared by every service
    app.state.index_service = IndexService(
        settings, app.state.parser_service, embedding_function=app.state.embedding, reranker=app.state.rerank_service
    )
    app.state.llm_service = LLMService(settings)
    app.state.feedback_service = FeedbackService(settings)
    app.state.answer_service = AnswerService(settings, app.state.index_service, app.state.llm_service)
    app.state.explain_service = ExplainService(settings, app.state.index_service, app.state.llm_service)
    app.state.map_service = MapService(settings, app.state.index_service, app.state.llm_service)
    app.state.impact_service = ImpactService(settings, app.state.index_service, app.state.llm_service, app.state.repo_service)
    app.state.story_service = StoryService(settings, app.state.repo_service, app.state.llm_service)
    app.state.similar_service = SimilarService(settings, app.state.llm_service, embedding_function=app.state.embedding)
    app.state.summary_service = SummaryService(
        settings, app.state.repo_service, app.state.index_service, app.state.llm_service
    )
    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
