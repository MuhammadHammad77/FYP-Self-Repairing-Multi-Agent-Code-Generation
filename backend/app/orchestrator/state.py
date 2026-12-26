"""Module M1 – Pipeline state – owner: Muhammad Hammad – implements FR-OR-01, FR-OR-04 (SRDS Figure 5.3: PipelineState)

The state that LangGraph saves in the checkpoint after every step. Only simple values are
kept here; the records themselves are in the platform database.
"""
from __future__ import annotations

from typing import TypedDict

from app.models import RunConfig


class PipelineState(TypedDict):
    project_id: str
    config: str  # RunConfig
    stage: str  # PipelineStage (Figure 5.15)
    rounds: int  # clarification rounds used
    cycle: int  # repair cycles used
    guidance: str | None
    guidance_used: bool
    requirements: list[dict]  # ScoredRequirement messages, with confidence and variants
    affected: list[str]  # codes of the requirements that were asked about in the last round
    next_stage: str | None  # decided by the routing rules after a scan or a test run (R3 to R9)
    repair_request: dict | None  # RepairRequest message for the next repair
    error: str | None  # set by a step that failed: rule R13 -> Halted


def initial_state(project_id: str, config: str = RunConfig.FULL.value) -> PipelineState:
    return PipelineState(
        project_id=project_id,
        config=config,
        stage="Submitted",
        rounds=0,
        cycle=0,
        guidance=None,
        guidance_used=False,
        requirements=[],
        affected=[],
        next_stage=None,
        repair_request=None,
        error=None,
    )
