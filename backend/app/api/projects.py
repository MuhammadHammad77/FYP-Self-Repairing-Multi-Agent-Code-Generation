"""Module M4 – Web interface API: projects – owner: Muhammad Hammad – implements FR-UI-02 (UC-02 steps 1–2)"""
from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_visible_project
from app.core.db import get_db
from app.core.security import get_current_user
from app.models import Project, User
from app.orchestrator.graph import Orchestrator, get_orchestrator
from app.schemas.projects import ProjectCreate, ProjectOut
from app.services import projects as svc

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Project:
    """Store the project and start the pipeline in the background (UC-02 steps 2 and 3)."""
    return orchestrator.create_project(db, user, body.app_type.value, body.client_request, body.title)


@router.get("", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Project]:
    return svc.list_projects(db, user)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project: Project = Depends(get_visible_project)) -> Project:
    return project
