from fastapi import FastAPI
from app.core.config import settings
from app.api.v1.router import api_router
from app.api.v2.router import api_router as api_v2_router


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
)

app.include_router(api_router, prefix=settings.API_V1_STR)
app.include_router(api_v2_router, prefix="/api/v2")

@app.get("/")
def root():
    return{"message": "Welcome to EldorSketch API. Visit /docs for Swagger documentation."}