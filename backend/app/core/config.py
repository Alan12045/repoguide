"""Application settings. Every tunable value is read from the environment (prefix REPOGUIDE_) or a .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "RepoGuide API"
    app_description: str = (
        "Backend for the RepoGuide browser extension: indexes GitHub repos and answers questions about them."
    )
    version: str = "0.2.0"
    environment: str = "development"

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "info"

    # HTTP surface
    api_prefix: str = ""
    docs_url: str = "/docs"

    # CORS: the extension calls from github.com pages and from its own chrome-extension:// origin.
    cors_allowed_origins: list[str] = ["https://github.com"]
    cors_allowed_origin_regex: str = r"chrome-extension://.*"
    cors_allowed_methods: list[str] = ["GET", "POST"]
    cors_allowed_headers: list[str] = ["*"]

    # Repository store and cloning. {repo} in the URL template expands to "owner/name".
    repo_store_dir: str = "data/repos"
    clone_url_template: str = "https://github.com/{repo}.git"
    clone_depth: int = 1
    clone_timeout_s: int = 300
    github_token: str | None = None  # optional; passed as a git extraheader, never in URLs or logs

    # Limits used by later features
    max_repo_files: int = 500

    model_config = SettingsConfigDict(env_prefix="REPOGUIDE_", env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
