from fastapi import APIRouter, Depends

from app.api.deps import get_health_service
from app.schemas.health import HealthResponse, RootResponse
from app.services.health_service import HealthService

router = APIRouter(tags=["meta"])


@router.get("/health", response_model=HealthResponse)
def health(service: HealthService = Depends(get_health_service)) -> HealthResponse:
    """Liveness check used by the extension's status chip."""
    return service.health()


@router.get("/", response_model=RootResponse)
def root(service: HealthService = Depends(get_health_service)) -> RootResponse:
    return service.root()
