from fastapi import Request

from app.services.health_service import HealthService


def get_health_service(request: Request) -> HealthService:
    """Services live on app.state so tests and later features can swap them."""
    return request.app.state.health_service
