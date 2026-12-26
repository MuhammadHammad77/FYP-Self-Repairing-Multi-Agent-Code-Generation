"""Module M2 – Requirement and escalation records – owner: Muhammad Hammad – implements FR-RQ-03..06, FR-OR-05

Reads and writes the requirements, interpretations and escalations tables. Only the
Orchestrator calls the functions that write (FR-OR-03).

escalations has only one text column for the question (Figure 5.4), so `question` holds the
ClarificationQuestion as JSON: code, round, question and options (decision D12).
"""
from __future__ import annotations

import json
import re
import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.models import (
    Escalation,
    EscalationKind,
    Interpretation,
    Project,
    ReqStatus,
    Requirement,
    User,
    utcnow,
)
from app.schemas.messages import (
    ClarificationQuestion,
    ExtractionResult,
    InterpretationContent,
)


class RequirementError(Exception):
    """The change is not possible; the message is shown to the client."""


# ---------------------------------------------------------------- read
def _code_no(code: str) -> int:
    m = re.fullmatch(r"R(\d+)", code)
    return int(m.group(1)) if m else 0


def list_requirements(db: Session, project_id: uuid.UUID) -> list[Requirement]:
    rows = db.scalars(select(Requirement).where(Requirement.project_id == project_id))
    return sorted(rows, key=lambda r: _code_no(r.code))


def list_interpretations(db: Session, project_id: uuid.UUID) -> list[Interpretation]:
    rows = db.scalars(select(Interpretation).where(Interpretation.project_id == project_id))
    return sorted(rows, key=lambda i: (i.content["round"], i.sample_no))


def question_of(esc: Escalation) -> dict:
    return json.loads(esc.question)


def list_questions(db: Session, project_id: uuid.UUID) -> list[Escalation]:
    rows = db.scalars(
        select(Escalation).where(
            Escalation.project_id == project_id, Escalation.kind == EscalationKind.CLARIFY.value
        )
    )
    return sorted(rows, key=lambda e: (question_of(e)["round"], _code_no(question_of(e)["code"])))


# ---------------------------------------------------------------- written by the pipeline
def _save_interpretations(db: Session, project_id: uuid.UUID, items: list[InterpretationContent], round_no: int) -> None:
    for row in list_interpretations(db, project_id):  # a step repeated after a crash must not store twice
        if row.content["round"] == round_no:
            db.delete(row)
    for item in items:
        db.add(Interpretation(project_id=project_id, sample_no=item.sample_no, content=item.model_dump()))


def save_extraction(db: Session, project_id: uuid.UUID, result: ExtractionResult) -> None:
    """UC-02 steps 4 and 6: store the interpretations and the requirements with confidence."""
    _save_interpretations(db, project_id, result.interpretations, 0)
    db.execute(delete(Requirement).where(Requirement.project_id == project_id))
    for r in result.requirements:
        db.add(
            Requirement(
                project_id=project_id, code=r.code, text=r.text, category=r.category, confidence=r.confidence
            )
        )


def _remove(db: Session, req: Requirement) -> None:
    """Delete a requirement but keep its questions (escalations.req_id may be empty)."""
    db.execute(update(Escalation).where(Escalation.req_id == req.req_id).values(req_id=None))
    db.delete(req)


def save_re_extraction(
    db: Session, project_id: uuid.UUID, result: ExtractionResult, round_no: int, threshold: float
) -> None:
    """UC-03 step 4: update text and confidence; remove what the client clearly does not want."""
    _save_interpretations(db, project_id, result.interpretations, round_no)
    rows = {r.code: r for r in list_requirements(db, project_id)}
    for new in result.requirements:
        row = rows.get(new.code)
        if row is None:
            continue
        if not new.needed and new.confidence >= threshold:
            _remove(db, row)
            continue
        row.confidence = new.confidence
        row.status = ReqStatus.EXTRACTED.value
        if new.needed:
            row.text, row.category = new.text, new.category


def remove_codes(db: Session, project_id: uuid.UUID, codes: list[str]) -> None:
    for row in list_requirements(db, project_id):
        if row.code in codes:
            _remove(db, row)


def save_questions(db: Session, project_id: uuid.UUID, questions: list[ClarificationQuestion], round_no: int) -> None:
    """FR-OR-05: one escalation record per question; the requirement is marked ESCALATED."""
    for old in list_questions(db, project_id):
        if question_of(old)["round"] == round_no:
            db.delete(old)
    rows = {r.code: r for r in list_requirements(db, project_id)}
    for q in questions:
        rows[q.code].status = ReqStatus.ESCALATED.value
        db.add(
            Escalation(
                project_id=project_id,
                req_id=rows[q.code].req_id,
                kind=EscalationKind.CLARIFY.value,
                question=json.dumps({"round": round_no, **q.model_dump()}, ensure_ascii=False),
            )
        )


def mark_assumed(db: Session, project_id: uuid.UUID, texts: dict[str, str]) -> None:
    """FR-RQ-05: majority text and status ASSUMED."""
    for row in list_requirements(db, project_id):
        if row.code in texts:
            row.text = texts[row.code]
            row.status = ReqStatus.ASSUMED.value


# ---------------------------------------------------------------- written for the client (UC-03, UC-04)
def answer_question(db: Session, esc: Escalation, answer: str, user: User) -> None:
    esc.answer, esc.answered_by, esc.answered_at = answer, user.user_id, utcnow()


def _find(db: Session, project: Project, req_id: uuid.UUID) -> Requirement:
    row = db.get(Requirement, req_id)
    if row is None or row.project_id != project.project_id:
        raise RequirementError("Requirement not found.")
    return row


def add_requirement(db: Session, project: Project, text: str, category: str) -> Requirement:
    used = [r.code for r in list_requirements(db, project.project_id)]
    used += [s["code"] for i in list_interpretations(db, project.project_id) for s in i.content["scores"]]
    row = Requirement(
        project_id=project.project_id,
        code=f"R{max(map(_code_no, used), default=0) + 1}",  # a deleted code is not used again
        text=text,
        category=category,
        confidence=1.0,  # written by the client, so there is no doubt
    )
    db.add(row)
    return row


def edit_requirement(db: Session, project: Project, req_id: uuid.UUID, text: str, category: str | None) -> Requirement:
    row = _find(db, project, req_id)
    if text != row.text:
        row.text, row.confidence, row.status = text, 1.0, ReqStatus.EXTRACTED.value
    if category:
        row.category = category
    return row


def delete_requirement(db: Session, project: Project, req_id: uuid.UUID) -> None:
    _remove(db, _find(db, project, req_id))


def confirm_all(db: Session, project: Project, user: User) -> None:
    """FR-RQ-06: every requirement gets the confirming user and time."""
    rows = list_requirements(db, project.project_id)
    if not rows:
        raise RequirementError("At least one requirement is needed.")
    now = utcnow()
    for row in rows:
        row.status, row.confirmed_by, row.confirmed_at = ReqStatus.CONFIRMED.value, user.user_id, now
