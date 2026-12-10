"""FastAPI entry point of the platform backend."""
from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(title=settings.app_name, version=settings.app_version)


@app.get("/api/health")
def health() -> dict:
    """Simple check that the backend is running."""
    return {"status": "ok", "version": settings.app_version, "llm_mode": settings.llm_mode}
