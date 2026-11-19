import time

from app.core.config import Settings
from app.schemas.health import HealthResponse, RootResponse


class HealthService:
    """Reports liveness. Kept as a service so routes stay thin and logic is testable on its own."""

    def __init__(self, settings: Settings, started_at: float | None = None) -> None:
        self._settings = settings
        self._started_at = started_at if started_at is not None else time.time()

    def health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            version=self._settings.version,
            uptime_s=round(time.time() - self._started_at, 1),
        )

    def root(self) -> RootResponse:
        return RootResponse(
            name=self._settings.app_name,
            version=self._settings.version,
            docs=self._settings.docs_url,
        )
