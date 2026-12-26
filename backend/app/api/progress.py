"""Module M4 – Web interface API: progress – owner: Muhammad Hammad – implements FR-UI-04 (UC-07; polling, decision D6)"""
from __future__ import annotations

from datetime import timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_visible_project
from app.core.db import get_db
from app.models import AgentMessage, PipelineStage, Project, utcnow
from app.schemas.requirements import LogEntry, ProgressOut

router = APIRouter(prefix="/api/projects/{project_id}", tags=["progress"])


def summarize(payload: dict) -> str:
    """One simple sentence per agent message for the log."""
    match payload["type"]:
        case "ExtractRequest":
            return f"Extract the requirements: 1 reference list and {payload['n_samples']} interpretations."
        case "ReExtractRequest":
            codes = ", ".join(a["code"] for a in payload["affected"])
            return f"Round {payload['round']}: extract {codes} again with the client's answers."
        case "ExtractionResult":
            parts = [f"{r['code']} {r['confidence']:.0%}" for r in payload["requirements"]]
            bad = f" ({payload['discarded']} invalid interpretations discarded)" if payload["discarded"] else ""
            return f"Confidence: {', '.join(parts)}{bad}."
        case "QuestionRequest":
            return f"Write a question about {payload['requirement']['code']}."
        case "ClarificationQuestion":
            return f"Question about {payload['code']}: {payload['question']}"
        case "HaltNotice":
            return f"Pipeline halted in {payload['stage']}: {payload['reason']}"
    return payload["type"]


@router.get("/progress", response_model=ProgressOut)
def get_progress(project: Project = Depends(get_visible_project), db: Session = Depends(get_db)) -> ProgressOut:
    messages = list(
        db.scalars(
            select(AgentMessage)
            .where(AgentMessage.project_id == project.project_id)
            .order_by(AgentMessage.created_at, text("rowid"))  # rowid: same clock tick, keep the insert order
        )
    )
    error = None
    if project.status == PipelineStage.Halted.value:
        error = next((m.payload["reason"] for m in reversed(messages) if m.payload["type"] == "HaltNotice"), None)
    created = project.created_at.replace(tzinfo=timezone.utc)  # SQLite returns the time without a zone
    return ProgressOut(
        status=project.status,
        repair_cycle=project.repair_cycles_used,
        elapsed_s=int((utcnow() - created).total_seconds()),
        tokens_used=project.tokens_used,
        error=error,
        log=[
            LogEntry(
                time=m.created_at, sender=m.sender, receiver=m.receiver, type=m.payload["type"],
                summary=summarize(m.payload),
            )
            for m in messages
        ],
    )
