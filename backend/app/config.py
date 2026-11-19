from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings, read from environment variables prefixed REPOGUIDE_ or a .env file."""

    app_name: str = "RepoGuide API"
    version: str = "0.1.0"
    # Origins allowed to call the API. The extension calls from the GitHub page, so allow github.com.
    allowed_origins: list[str] = ["https://github.com", "http://localhost:8000"]
    max_repo_files: int = 500

    model_config = SettingsConfigDict(env_prefix="REPOGUIDE_", env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
