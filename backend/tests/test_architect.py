"""Module M3 – Architect Agent in the pipeline – owner: Muhammad Hammad – FR-AR-01, FR-AR-03, FR-AR-04, UC-05 step 1"""
import json

from sqlalchemy import select

from app.core.db import SessionLocal
from app.models import AgentMessage, CodeFile
from app.orchestrator.graph import Orchestrator
from app.services import architecture as arch_svc
from tests.test_pipeline import AGREE, BOOK, flow  # noqa: F401 - flow is a fixture
from tests.test_template_engine import CLINIC, column, spec_with

GOOD = json.dumps(CLINIC)
BAD = spec_with(column(type="varchar")).model_dump_json()
BAD_2 = spec_with(column(name="class")).model_dump_json()


def confirmed(flow, **answers):  # noqa: F811
    f = flow({**AGREE, **{f"architect.{k}": v for k, v in answers.items()}}).run()
    f.orch.confirm_requirements(f.db, f.fresh(), f.user)
    return f


def messages(f):
    with SessionLocal() as db:
        rows = db.scalars(select(AgentMessage).where(AgentMessage.project_id == f.pid).order_by(AgentMessage.created_at))
        return [(m.sender, m.receiver, m.payload) for m in rows]


def test_a_valid_design_is_stored_with_the_skeleton(flow):  # noqa: F811
    f = confirmed(flow, design=GOOD)
    assert f.status == "BundleReady"
    assert arch_svc.get_spec(f.db, f.pid) == spec_with()
    rows = list(f.db.scalars(select(CodeFile).where(CodeFile.project_id == f.pid)))
    skeleton = [r for r in rows if r.version == 0]
    assert len(skeleton) == 12 and {r.repair_cycle for r in rows} == {0}
    workspace = arch_svc.workspace_of(f.pid)
    for r in (r for r in skeleton if "appointments" not in r.path):  # the Developer Agent has filled these
        assert (workspace / r.path).read_text(encoding="utf-8") == r.content
    # the agent got the confirmed requirements and was called once
    [(key, temperature, prompt)] = [c for c in f.provider.calls if c[0].startswith("architect")]
    assert (key, temperature) == ("architect.design", 0.0)
    assert f"R1 (rule): {BOOK}" in prompt


def test_an_invalid_design_is_corrected_once(flow):  # noqa: F811
    f = confirmed(flow, design=BAD, correct=GOOD)
    assert f.status == "BundleReady"
    assert arch_svc.get_spec(f.db, f.pid) == spec_with()
    prompt = next(c[2] for c in f.provider.calls if c[0] == "architect.correct")
    assert "db_schema.tables[0].columns[5].type: 'varchar' is not allowed" in prompt  # the structured error
    assert '"varchar"' in prompt  # and the previous design
    reports = [p for _, _, p in messages(f) if p["type"] == "ValidationReport"]
    assert [len(r["errors"]) for r in reports] == [1, 0]


def test_a_second_invalid_design_halts_the_pipeline(flow):  # noqa: F811
    f = confirmed(flow, design=BAD, correct=BAD_2)
    assert f.status == "Halted"
    assert [k for k in f.provider.keys() if k.startswith("architect")] == ["architect.design", "architect.correct"]
    notice = messages(f)[-1][2]
    assert notice["type"] == "HaltNotice" and notice["stage"] == "Designing"
    assert "still not valid after one correction" in notice["reason"] and "Python keyword" in notice["reason"]
    assert arch_svc.get_spec(f.db, f.pid) is None
    assert not arch_svc.workspace_of(f.pid).exists()


def test_an_answer_that_is_no_design_halts_after_one_retry(flow):  # noqa: F811
    f = confirmed(flow, design="I cannot do this.")
    assert f.status == "Halted"
    assert f.provider.keys().count("architect.design") == 2


def test_designing_continues_after_a_restart(flow, monkeypatch):  # noqa: F811
    f = flow({**AGREE, "architect.design": GOOD}).run()
    with monkeypatch.context() as m:
        m.setattr(Orchestrator, "_start", lambda self, pid: None)  # the server stops right after the click
        f.orch.confirm_requirements(f.db, f.fresh(), f.user)
    assert f.status == "Designing"
    f.restart()
    f.orch.recover()
    assert f.status == "BundleReady"


def test_a_project_that_ended_in_designing_before_phase_5_continues(flow, monkeypatch):  # noqa: F811
    """Until Phase 4 the graph ended after Designing, without a design."""
    f = flow({**AGREE, "architect.design": GOOD}).run()
    f.confirm_with_an_older_version(monkeypatch, "_designing")
    assert f.status == "Designing"
    f.orch.recover()
    assert f.status == "BundleReady"
    f.orch.recover()  # a finished run is not started again
    assert f.provider.keys().count("architect.design") == 1
