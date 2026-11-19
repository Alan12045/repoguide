import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings

settings = get_settings()
started_at = time.time()

app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="Backend for the RepoGuide browser extension: indexes GitHub repos and answers questions about them.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=r"chrome-extension://.*",
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health", tags=["meta"])
def health() -> dict:
    """Liveness check used by the extension's status chip."""
    return {"status": "ok", "version": settings.version, "uptime_s": round(time.time() - started_at, 1)}


@app.get("/", tags=["meta"])
def root() -> dict:
    return {"name": settings.app_name, "version": settings.version, "docs": "/docs"}
