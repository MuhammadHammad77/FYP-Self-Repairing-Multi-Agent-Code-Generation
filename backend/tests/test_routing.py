"""Module M1 – routing tests, one per rule R1–R13 – owner: Muhammad Hammad – SRDS 5.6.2"""
import pytest

from app.models import PipelineStage as S
from app.orchestrator import routing as r
from app.orchestrator.state import initial_state


def state(*confidences, **values):
    reqs = [{"code": f"R{i}", "text": "t", "confidence": c, "variants": []} for i, c in enumerate(confidences, 1)]
    return {**initial_state("p"), "requirements": reqs, **values}


@pytest.mark.parametrize("rounds", [0, 1])
def test_r1_low_agreement_asks_the_client(rounds):
    route = r.escalation_gate(state(0.4, 1.0, rounds=rounds), 0.6)
    assert (route.stage, route.rule, route.updates) == (S.AwaitingEscalationAnswer, "R1", {"rounds": rounds + 1})


@pytest.mark.parametrize(
    "st",
    [
        state(0.6, 0.8, 1.0),  # exactly 0.6 is not below the threshold
        state(0.2, rounds=2),
        state(0.2, config="NO_ESCALATION"),
        state(),
    ],
)
def test_r2_goes_to_confirmation(st):
    route = r.escalation_gate(st, 0.6)
    assert (route.stage, route.rule, route.updates) == (S.AwaitingConfirmation, "R2", {})


def test_majority_variant():
    assert r.resolve_by_majority({"text": "a", "variants": [{"text": "b", "votes": 3}, {"text": "a", "votes": 2}]}) == "b"
    assert r.resolve_by_majority({"text": "a", "variants": []}) == "a"


@pytest.mark.parametrize("cycle", [0, 1, 2])
def test_r3_blocked_scan_is_repaired(cycle):
    route = r.route_after_scan(state(cycle=cycle), blocked=True)
    assert (route.stage, route.rule, route.updates) == (S.Repairing, "R3", {"cycle": cycle + 1})


def test_r4_blocked_scan_at_the_limit():
    route = r.route_after_scan(state(cycle=3), blocked=True)
    assert (route.stage, route.rule) == (S.RepairEscalated, "R4")


def test_r5_clean_scan_goes_to_testing():
    route = r.route_after_scan(state(cycle=3), blocked=False)
    assert (route.stage, route.rule) == (S.Testing, "R5")


def test_r6_all_tests_pass():
    route = r.route_after_tests(state(cycle=3), all_passed=True)
    assert (route.stage, route.rule) == (S.BundleReady, "R6")


def test_r7_no_repair_configuration():
    route = r.route_after_tests(state(config="NO_REPAIR"), all_passed=False)
    assert (route.stage, route.rule) == (S.BundleReady, "R7")


def test_r8_failed_tests_are_repaired():
    route = r.route_after_tests(state(cycle=2), all_passed=False)
    assert (route.stage, route.rule, route.updates) == (S.Repairing, "R8", {"cycle": 3})


def test_r9_failed_tests_at_the_limit():
    route = r.route_after_tests(state(cycle=3), all_passed=False)
    assert (route.stage, route.rule) == (S.RepairEscalated, "R9")


def test_at_most_three_repairs_and_four_test_runs():
    st, runs = state(), 0
    while True:
        runs += 1
        route = r.route_after_tests(st, all_passed=False)
        if route.stage is not S.Repairing:
            break
        st.update(route.updates)
    assert (runs, st["cycle"], route.stage) == (4, 3, S.RepairEscalated)


def test_r10_guidance_only_once():
    route = r.route_after_repair_answer(state(cycle=3), "guidance")
    assert (route.stage, route.rule, route.updates) == (S.Repairing, "R10", {"cycle": 1, "guidance_used": True})
    with pytest.raises(ValueError, match="only once"):
        r.route_after_repair_answer(state(guidance_used=True), "guidance")


def test_r11_r12_client_decisions():
    assert r.route_after_repair_answer(state(), "accept_partial").stage is S.PartiallyCompleted
    assert r.route_after_repair_answer(state(), "abort").stage is S.Aborted
    with pytest.raises(ValueError):
        r.route_after_repair_answer(state(), "other")


def test_r13_error_halts():
    route = r.halt(state(error="Token budget reached"))
    assert (route.stage, route.rule) == (S.Halted, "R13")
    assert r.halt(state()) is None
