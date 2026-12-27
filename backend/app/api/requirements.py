"""Module M4 – Web interface API: requirements – owner: Muhammad Hammad – implements FR-UI-03 (UC-04), FR-RQ-06"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_visible_project
from app.core.config import settings
from app.core.db import get_db
from app.core.security import get_current_user
from app.models import Project, Requirement, User
from app.models import Settings as SettingsRow
from app.orchestrator.graph import Orchestrator, get_orchestrator
from app.schemas.requirements import InterpretationsOut, RequirementCreate, RequirementOut, RequirementUpdate
from app.services import requirements as svc

router = APIRouter(prefix="/api/projects/{project_id}", tags=["requirements"])


@router.get("/interpretations", response_model=InterpretationsOut)
def list_interpretations(
    project: Project = Depends(get_visible_project), db: Session = Depends(get_db)
) -> InterpretationsOut:
    """The interpretations with the similarity scores that explain every confidence value."""
    return InterpretationsOut(
        threshold=db.get(SettingsRow, 1).threshold,
        similarity_threshold=settings.same_meaning_threshold,
        interpretations=[i.content for i in svc.list_interpretations(db, project.project_id)],
    )


@router.get("/requirements", response_model=list[RequirementOut])
def list_requirements(
    project: Project = Depends(get_visible_project), db: Session = Depends(get_db)
) -> list[Requirement]:
    return svc.list_requirements(db, project.project_id)


@router.post("/requirements", response_model=RequirementOut, status_code=status.HTTP_201_CREATED)
def add_requirement(
    body: RequirementCreate,
    project: Project = Depends(get_visible_project),
    db: Session = Depends(get_db),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Requirement:
    return orchestrator.add_requirement(db, project, body.text, body.category)


@router.post("/requirements/confirm", response_model=list[RequirementOut])
def confirm_requirements(
    project: Project = Depends(get_visible_project),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> list[Requirement]:
    orchestrator.confirm_requirements(db, project, user)
    return svc.list_requirements(db, project.project_id)


@router.put("/requirements/{req_id}", response_model=RequirementOut)
def update_requirement(
    req_id: uuid.UUID,
    body: RequirementUpdate,
    project: Project = Depends(get_visible_project),
    db: Session = Depends(get_db),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Requirement:
    return orchestrator.update_requirement(db, project, req_id, body.text, body.category)


@router.delete("/requirements/{req_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_requirement(
    req_id: uuid.UUID,
    project: Project = Depends(get_visible_project),
    db: Session = Depends(get_db),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Response:
    orchestrator.delete_requirement(db, project, req_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
