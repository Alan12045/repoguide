from fastapi import APIRouter

from app.api.routes import answers, health, indexing, repos

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(repos.router)
api_router.include_router(indexing.router)
api_router.include_router(answers.router)
