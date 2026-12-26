"""Module M4 – Requirements, questions and progress API schemas – owner: Muhammad Hammad – implements FR-UI-02..04"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.messages import Category, InterpretationContent, ReqText


class RequirementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    req_id: uuid.UUID
    code: str
    text: str
    category: str
    confidence: float
    status: str
    confirmed_by: uuid.UUID | None
    confirmed_at: datetime | None


class RequirementCreate(BaseModel):
    text: ReqText
    category: Category = "action"


class RequirementUpdate(BaseModel):
    text: ReqText
    category: Category | None = None


class InterpretationsOut(BaseModel):
    threshold: float  # below this confidence a question is asked
    similarity_threshold: float  # from this similarity two requirements have the same meaning
    interpretations: list[InterpretationContent]


class QuestionOut(BaseModel):
    escalation_id: uuid.UUID
    code: str
    round: int
    question: str
    options: list[str]
    answer: str | None
    answered_at: datetime | None


class AnswerIn(BaseModel):
    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AnswerOut(BaseModel):
    open_questions: int


class LogEntry(BaseModel):
    time: datetime
    sender: str
    receiver: str
    type: str
    summary: str


class ProgressOut(BaseModel):
    status: str
    repair_cycle: int
    elapsed_s: int
    tokens_used: int
    error: str | None  # why the pipeline halted
    log: list[LogEntry]
