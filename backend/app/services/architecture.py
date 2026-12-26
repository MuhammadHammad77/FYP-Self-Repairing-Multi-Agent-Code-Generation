"""Module M3 – Architecture records – owner: Muhammad Hammad – implements FR-AR-01, FR-AR-04

Writes the tables architecture_specs and code_files. Only the Orchestrator calls these
functions (FR-OR-03). Skeleton files are version 0; the Developer Agent starts with version 1.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import ArchitectureSpec, CodeFile
from app.schemas.architecture import SkeletonFile, SpecContent

SKELETON_VERSION = 0


def workspace_of(project_id: uuid.UUID) -> Path:
    return Path(settings.workspaces_dir) / str(project_id)


def save_design(db: Session, project_id: uuid.UUID, spec: SpecContent, files: list[SkeletonFile]) -> None:
    """Store the specification and the skeleton. A repeated step (after a restart) replaces the old rows."""
    db.execute(delete(ArchitectureSpec).where(ArchitectureSpec.project_id == project_id))
    db.execute(delete(CodeFile).where(CodeFile.project_id == project_id, CodeFile.version == SKELETON_VERSION))
    db.add(ArchitectureSpec(project_id=project_id, **spec.model_dump(mode="json")))
    db.add_all(
        CodeFile(project_id=project_id, path=f.path, content=f.content, version=SKELETON_VERSION, repair_cycle=0)
        for f in files
    )


def get_spec(db: Session, project_id: uuid.UUID) -> SpecContent | None:
    row = db.scalar(select(ArchitectureSpec).where(ArchitectureSpec.project_id == project_id))
    if row is None:
        return None
    return SpecContent.model_validate(
        {"db_schema": row.db_schema, "api_contract": row.api_contract, "page_list": row.page_list}
    )
