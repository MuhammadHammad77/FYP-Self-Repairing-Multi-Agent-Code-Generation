"""Module M1 – tests for the bounded repair loop – owner: Muhammad Hammad – FR-OR-04, FR-QA-04..06, FR-SD-01/02, rules R3 to R9

The LLM and the sandbox are scripted; Bandit is real.
"""
import pytest

from app.models import AgentMessage, Escalation, PipelineStage
from app.models import Settings as SettingsRow
from app.services import build as svc
from app.services.architecture import workspace_of
from app.services.sandbox_runner import SandboxError
from tests.fakes import CODE_FILES, ROUTER, FakeSandbox, code
from tests.test_pipeline import AGREE, flow  # noqa: F401  (flow is a fixture)

FAIL, PASS = {"test_book"}, set()
UNSAFE = "import subprocess\n\n\ndef run(cmd):\n    return subprocess.run(cmd, shell=True)\n"
REPAIRS = {f"developer.repair.{n}": code(f"repair = {n}\n", [ROUTER]) for n in (1, 2, 3, 4)}


@pytest.fixture
def build(flow):  # noqa: F811
    def make(*failing, answers=None, **kw):
        f = flow({**AGREE, **REPAIRS, **(answers or {})}, sandbox=FakeSandbox(*failing), **kw).run()
        f.orch.confirm_requirements(f.db, f.fresh(), f.user)
        f.db.expire_all()
        return f

    return make


def runs(f):
    return [(r.cycle, r.passed, r.failed) for r in svc.list_runs(f.db, f.pid)]


def repairs(f):
    return [(r.cycle, r.failure_class, r.resolved) for r in svc.list_repairs(f.db, f.pid)]


def types(f):
    return [m.payload["type"] for m in f.db.query(AgentMessage).order_by(AgentMessage.created_at)]


def test_code_that_passes_needs_no_repair(build):
    f = build(PASS)
    assert f.status == "BundleReady" and runs(f) == [(0, 1, 0)] and repairs(f) == []
    assert f.fresh().repair_cycles_used == 0
    assert {v.path for v in svc.file_versions(f.db, f.pid) if v.version == 1} == set(CODE_FILES)


def test_one_failed_test_one_successful_repair(build):
    f = build(FAIL, PASS)
    assert f.status == "BundleReady" and f.fresh().repair_cycles_used == 1
    assert runs(f) == [(0, 0, 1), (1, 1, 0)] and repairs(f) == [(1, "ASSERTION", True)]
    assert f.sandbox.workspaces == ["x = 1\n", "repair = 1\n"]  # the repaired code was really tested
    assert [(v.version, v.repair_cycle) for v in svc.file_versions(f.db, f.pid) if v.path == ROUTER] == [(0, 0), (1, 0), (2, 1)]
    assert types(f).count("ScanResult") == 2  # a scan before every run


def test_at_most_three_repairs_and_four_test_runs(build):
    f = build(FAIL)
    assert f.status == "RepairEscalated" and f.fresh().repair_cycles_used == 3
    assert runs(f) == [(0, 0, 1), (1, 0, 1), (2, 0, 1), (3, 0, 1)]
    assert [r[0] for r in repairs(f)] == [1, 2, 3] and not any(r[2] for r in repairs(f))
    assert f.sandbox.workspaces[-1] == "repair = 3\n"  # the last allowed repair was tested
    assert "developer.repair.4" not in f.provider.keys()
    [esc] = f.db.query(Escalation).filter_by(kind="REPAIR_FAILED")
    assert esc.answer is None and '"cycles":3' in esc.question


def test_the_limit_and_the_timeout_come_from_the_settings(flow):  # noqa: F811
    f = flow({**AGREE, **REPAIRS}, sandbox=FakeSandbox(FAIL)).run()
    row = f.db.get(SettingsRow, 1)
    row.max_repair_cycles, row.sandbox_timeout_s = 1, 77
    f.db.commit()
    f.orch.confirm_requirements(f.db, f.fresh(), f.user)
    f.db.expire_all()
    assert f.status == "RepairEscalated" and len(runs(f)) == 2 and f.sandbox.timeout_s == 77


def test_no_repair_configuration_runs_the_tests_once(build):
    f = build(FAIL, config="NO_REPAIR")
    assert f.status == "BundleReady" and runs(f) == [(0, 0, 1)] and repairs(f) == []


def test_unsafe_code_never_runs_and_the_repair_counts(build):
    still_unsafe = {f"developer.repair.{n}": code(UNSAFE) for n in (1, 2, 3)}
    f = build(PASS, answers={"developer.generate": code(UNSAFE), **still_unsafe})
    assert f.status == "RepairEscalated" and runs(f) == [] and f.sandbox.workspaces == []
    assert repairs(f) == [(n, "SECURITY_BLOCK", False) for n in (1, 2, 3)]


def test_security_block_is_repaired_and_then_tested(build):
    f = build(PASS, answers={"developer.generate": code(UNSAFE), "developer.repair.1": code("safe = 1\n")})
    assert f.status == "BundleReady" and f.sandbox.workspaces == ["safe = 1\n"]
    assert repairs(f) == [(1, "SECURITY_BLOCK", True)] and runs(f) == [(1, 1, 0)]
    assert svc.list_repairs(f.db, f.pid)[0].run_id is None


def test_docker_problem_halts_and_is_not_a_repair_cycle(build):
    f = build(SandboxError("Docker is not running."))
    assert f.status == "Halted" and f.fresh().repair_cycles_used == 0 and repairs(f) == [] == runs(f)
    notice = f.db.query(AgentMessage).filter_by(receiver="Administrator").one().payload
    assert notice["stage"] == "Testing" and notice["reason"] == "Docker is not running."


@pytest.mark.parametrize("key", ["developer.generate", "qa.tests", "developer.repair.1"])
def test_invalid_answers_halt(build, key):
    f = build(FAIL, answers={key: "bad"})
    assert f.status == "Halted"


def test_crash_during_a_repair_repeats_only_that_step(flow):  # noqa: F811
    class ServerStopped(BaseException):
        pass

    answers = {**AGREE, **REPAIRS, "developer.repair.1": [ServerStopped(), code("repair = 1\n", [ROUTER])]}
    f = flow(answers, sandbox=FakeSandbox(FAIL, PASS)).run()
    with pytest.raises(ServerStopped):
        f.orch.confirm_requirements(f.db, f.fresh(), f.user)
    assert f.status == PipelineStage.Repairing.value
    f.restart()
    f.orch.recover()
    f.db.expire_all()
    assert f.status == "BundleReady" and runs(f) == [(0, 0, 1), (1, 1, 0)] and repairs(f) == [(1, "ASSERTION", True)]
    assert f.provider.keys().count("developer.generate") == 1


def test_a_project_that_ended_after_the_design_before_phase_6_continues(flow, monkeypatch):  # noqa: F811
    f = flow({**AGREE, **REPAIRS}, sandbox=FakeSandbox(PASS)).run()
    f.confirm_with_an_older_version(monkeypatch, "_generating_code")
    assert f.status == "GeneratingCode"
    f.orch.recover()
    assert f.status == "BundleReady" and f.provider.keys().count("architect.design") == 1


def test_workspace_has_the_tested_files(build):
    f = build(FAIL, PASS)
    text = (workspace_of(f.pid) / "tests/test_requirements.py").read_text(encoding="utf-8")
    assert '@pytest.mark.req("R1")' in text
