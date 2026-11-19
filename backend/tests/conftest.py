import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    return Settings(version="9.9.9", app_name="Test API", cors_allowed_origins=["https://github.com"])


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))
