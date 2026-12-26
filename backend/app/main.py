"""Shared base – FastAPI entry point – owner: Muhammad Hammad

Creates the platform database on start-up, registers the API routers and turns database
errors into a clear message (UC-01 exception: "try again later").
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.api import auth, escalations, progress, projects, requirements, results
from app.core.config import get_jwt_secret, settings
from app.core.db import init_db
from app.orchestrator.graph import WrongStage, close_orchestrator, get_orchestrator
from app.services.requirements import RequirementError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_jwt_secret()  # warns once if JWT_SECRET is missing
    settings.workspaces_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    get_orchestrator().recover()  # continue projects that a restart interrupted
    yield
    close_orchestrator()


app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)
app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(escalations.router)
app.include_router(requirements.router)
app.include_router(progress.router)
app.include_router(results.router)


@app.exception_handler(OperationalError)
async def database_unavailable(_: Request, __: OperationalError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "The database is not available. Please try again later."})


@app.exception_handler(WrongStage)
@app.exception_handler(RequirementError)
async def not_possible_now(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return simple, readable messages: one string per wrong field."""
    messages = []
    for err in exc.errors():
        field = ".".join(str(p) for p in err.get("loc", []) if p != "body")
        msg = str(err.get("msg", "Invalid value")).removeprefix("Value error, ")
        messages.append(f"{field}: {msg}" if field else msg)
    return JSONResponse(status_code=422, content={"detail": "; ".join(messages), "errors": messages})


@app.get("/api/health")
def health() -> dict:
    """Simple check that the backend is running."""
    return {"status": "ok", "version": settings.app_version, "llm_mode": settings.llm_mode}
