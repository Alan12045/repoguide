from fastapi import Request

from app.services.health_service import HealthService
from app.services.index_service import IndexService
from app.services.repo_service import RepoService


def get_health_service(request: Request) -> HealthService:
    """Services live on app.state so tests and later features can swap them."""
    return request.app.state.health_service


def get_repo_service(request: Request) -> RepoService:
    return request.app.state.repo_service


def get_index_service(request: Request) -> IndexService:
    return request.app.state.index_service
