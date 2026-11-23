from fastapi import APIRouter

from app.api.v2.endpoints import generation

api_router = APIRouter()
api_router.include_router(generation.router, tags=["AI generation v2"])
