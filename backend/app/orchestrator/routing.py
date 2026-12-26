"""Module M1 – Routing rules R1–R13 – owner: Muhammad Hammad – implements SRDS 5.6.2 (decision table), FR-OR-04, FR-RQ-03..05

Plain functions without side effects: they look at the state and return a Route (next stage,
the rule that decided, and the values to change). The graph calls them; the tests check every rule.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.models import PipelineStage as S
from app.models import RunConfig
from app.orchestrator.state import PipelineState


@dataclass(frozen=True)
class Route:
    stage: S
    rule: str
    updates: dict = field(default_factory=dict)


def low_agreement(state: PipelineState, threshold: float) -> list[dict]:
    """Requirements with confidence below the threshold (0.6 itself is accepted)."""
    return [r for r in state["requirements"] if r["confidence"] < threshold]


def escalation_gate(state: PipelineState, threshold: float, max_rounds: int = 2) -> Route:
    """R1: ask the client. R2: continue to confirmation (majority vote for low-agreement items)."""
    low = low_agreement(state, threshold)
    if low and state["rounds"] < max_rounds and state["config"] != RunConfig.NO_ESCALATION.value:
        return Route(S.AwaitingEscalationAnswer, "R1", {"rounds": state["rounds"] + 1})
    return Route(S.AwaitingConfirmation, "R2")


def resolve_by_majority(requirement: dict) -> str:
    """Text with the most votes; the reference text wins a tie (variants are already sorted)."""
    variants = requirement["variants"]
    return variants[0]["text"] if variants else requirement["text"]


def route_after_scan(state: PipelineState, blocked: bool, max_cycles: int = 3) -> Route:
    """R3–R5: after the Bandit scan."""
    if not blocked:
        return Route(S.Testing, "R5")
    if state["cycle"] < max_cycles:
        return Route(S.Repairing, "R3", {"cycle": state["cycle"] + 1})
    return Route(S.RepairEscalated, "R4")


def route_after_tests(state: PipelineState, all_passed: bool, max_cycles: int = 3) -> Route:
    """R6–R9: after a sandbox test run."""
    if all_passed:
        return Route(S.BundleReady, "R6")
    if state["config"] == RunConfig.NO_REPAIR.value:
        return Route(S.BundleReady, "R7")
    if state["cycle"] < max_cycles:
        return Route(S.Repairing, "R8", {"cycle": state["cycle"] + 1})
    return Route(S.RepairEscalated, "R9")


def route_after_repair_answer(state: PipelineState, answer: str) -> Route:
    """R10–R12: the client's decision in RepairEscalated (used by UC-06)."""
    if answer == "guidance":
        if state["guidance_used"]:
            raise ValueError("Guidance can be given only once.")
        return Route(S.Repairing, "R10", {"cycle": 1, "guidance_used": True})
    if answer == "accept_partial":
        return Route(S.PartiallyCompleted, "R11")
    if answer == "abort":
        return Route(S.Aborted, "R12")
    raise ValueError(f"Unknown answer '{answer}'.")


def halt(state: PipelineState) -> Route | None:
    """R13: a platform error, an output invalid twice or a used-up token budget stops the pipeline."""
    return Route(S.Halted, "R13") if state["error"] else None
