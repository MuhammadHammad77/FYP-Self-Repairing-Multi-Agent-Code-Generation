"""Module M4 – Web interface API: clarification questions – owner: Muhammad Hammad – implements FR-UI-02 (UC-03), FR-OR-05"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_visible_project
from app.core.db import get_db
from app.core.security import get_current_user
from app.models import Escalation, EscalationKind, Project, User
from app.orchestrator.graph import Orchestrator, get_orchestrator
from app.schemas.requirements import AnswerIn, AnswerOut, QuestionOut
from app.services import requirements as svc

router = APIRouter(prefix="/api/projects/{project_id}/escalations", tags=["escalations"])


@router.get("", response_model=list[QuestionOut])
def list_questions(project: Project = Depends(get_visible_project), db: Session = Depends(get_db)) -> list[QuestionOut]:
    """All clarification questions of the project, open and answered, oldest round first."""
    return [
        QuestionOut(
            escalation_id=e.escalation_id, answer=e.answer, answered_at=e.answered_at, **svc.question_of(e)
        )
        for e in svc.list_questions(db, project.project_id)
    ]


@router.post("/{escalation_id}/answer", response_model=AnswerOut)
def answer_question(
    escalation_id: uuid.UUID,
    body: AnswerIn,
    project: Project = Depends(get_visible_project),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> AnswerOut:
    esc = db.get(Escalation, escalation_id)
    if esc is None or esc.project_id != project.project_id or esc.kind != EscalationKind.CLARIFY.value:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Question not found.")
    return AnswerOut(open_questions=orchestrator.submit_answer(db, project, esc, body.answer, user))
