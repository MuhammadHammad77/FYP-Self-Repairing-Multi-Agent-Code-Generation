"""Module M4 – Web interface API: shared dependencies – owner: Muhammad Hammad – implements NFR 4.2.4"""
from __future__ import annotations

import uuid

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import get_current_user
from app.models import Project, User
from app.services import projects as svc


def get_visible_project(
    project_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Project:
    """The project, if this user may see it; otherwise 404."""
    project = svc.get_project_for_user(db, user, project_id)
    if project is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found.")
    return project
