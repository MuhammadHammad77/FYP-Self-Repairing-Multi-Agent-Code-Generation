"""Module M1 – Message schemas – owner: Muhammad Hammad – implements FR-OR-02, FR-RQ-01

Every message between the Orchestrator and an agent is one of these Pydantic models.
The first group checks what the LLM returns; the second group is what the Orchestrator and
the Requirements Agent send to each other (stored in agent_messages).
"""
from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, ValidationInfo, model_validator

ReqText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
Category = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=40)]

NOT_NEEDED_OPTION = "This is not needed."


# ---------------------------------------------------------------- LLM output
class RequirementItem(BaseModel):
    text: ReqText
    category: Category


class RequirementList(BaseModel):
    """One extraction: the reference list or one interpretation."""

    requirements: list[RequirementItem] = Field(min_length=1, max_length=30)


class ReExtractedItem(BaseModel):
    code: str
    needed: bool = True  # False when the client's answer says the requirement is not wanted
    text: ReqText
    category: Category


class ReExtractedList(BaseModel):
    """Re-extraction after answers. Must contain every affected code (given as validation context)."""

    requirements: list[ReExtractedItem]

    @model_validator(mode="after")
    def _all_codes_present(self, info: ValidationInfo) -> ReExtractedList:
        wanted = (info.context or {}).get("codes")
        if wanted is not None:
            missing = [c for c in wanted if c not in {r.code for r in self.requirements}]
            if missing:
                raise ValueError(f"missing requirement codes: {', '.join(missing)}")
            first = {r.code: r for r in reversed(self.requirements)}
            self.requirements = [first[c] for c in wanted]  # ignore codes that were not asked for
        return self


class QuestionText(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]


# ---------------------------------------------------------------- scoring results
class Variant(BaseModel):
    """One wording of a requirement and how many interpretations voted for it."""

    text: str
    votes: int


class ScoredRequirement(BaseModel):
    code: str
    text: str
    category: str
    confidence: float = Field(ge=0, le=1)
    needed: bool = True
    variants: list[Variant] = []  # the reference wording and the disagreeing ones, most votes first
    omitted: int = 0  # interpretations that do not contain the requirement at all


class MatchScore(BaseModel):
    """Why a reference requirement matched (or not) in one interpretation (decision D5)."""

    code: str
    text: str = ""  # the reference text that was compared
    best_text: str | None
    similarity: float
    match: bool


class InterpretationContent(BaseModel):
    """Stored in interpretations.content."""

    round: int = 0
    sample_no: int
    requirements: list[RequirementItem]
    scores: list[MatchScore]


# ---------------------------------------------------------------- Orchestrator <-> Requirements Agent
class ExtractRequest(BaseModel):
    client_request: str
    app_type: str
    n_samples: int


class AffectedRequirement(BaseModel):
    code: str
    text: str
    category: str
    question: str
    answer: str


class ReExtractRequest(BaseModel):
    client_request: str
    app_type: str
    n_samples: int
    round: int
    affected: list[AffectedRequirement] = Field(min_length=1)


class ExtractionResult(BaseModel):
    requirements: list[ScoredRequirement]
    interpretations: list[InterpretationContent]
    discarded: int = 0  # interpretations that stayed invalid after one re-sample


class QuestionRequest(BaseModel):
    client_request: str
    requirement: ScoredRequirement


class ClarificationQuestion(BaseModel):
    code: str
    question: str
    options: list[str]


class HaltNotice(BaseModel):
    """Orchestrator -> Administrator when the pipeline halts (rule R13)."""

    stage: str
    reason: str
