"""Module M1 – Project records – owner: Muhammad Hammad – implements UC-02 steps 1–2, NFR 4.2.4"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PipelineStage, Project, Role, RunConfig, User


def make_title(client_request: str, max_words: int = 8) -> str:
    words = client_request.split()
    title = " ".join(words[:max_words])
    return title + ("..." if len(words) > max_words else "")


def create_project(db: Session, user: User, app_type: str, client_request: str, title: str | None = None) -> Project:
    project = Project(
        user_id=user.user_id,
        title=(title or "").strip() or make_title(client_request),
        app_type=app_type,
        client_request=client_request,
        status=PipelineStage.Submitted.value,
        config=RunConfig.FULL.value,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def list_projects(db: Session, user: User) -> list[Project]:
    """Clients see only their own projects; Administrators see all (NFR 4.2.4)."""
    query = select(Project).order_by(Project.created_at.desc())
    if user.role != Role.ADMIN.value:
        query = query.where(Project.user_id == user.user_id)
    return list(db.scalars(query))


def get_project_for_user(db: Session, user: User, project_id: uuid.UUID) -> Project | None:
    """Return the project only if the user may see it; otherwise None (shown as 404)."""
    project = db.get(Project, project_id)
    if project is None:
        return None
    if user.role != Role.ADMIN.value and project.user_id != user.user_id:
        return None
    return project
