"""Module M1 – tests for the build records – owner: Muhammad Hammad – FR-DV-03 (storage), FR-OR-03"""
import pytest

from app.core.db import SessionLocal
from app.models import EscalationKind, Project, Requirement, TestRun, User
from app.models import Escalation, TestResult
from app.schemas.build import FileContent, GeneratedTest, RepairNotice, TestOutcome, TestRunReport
from app.services import build as svc

P = "app/routers/appointments.py"


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture
def pid(db):
    user = User(name="A", email="a@example.com", password_hash="x")
    db.add(user)
    db.flush()
    project = Project(user_id=user.user_id, title="t", app_type="BOOKING", client_request="Clinic")
    db.add(project)
    db.flush()
    db.add(Requirement(project_id=project.project_id, code="R1", text="Book.", category="rule", confidence=1))
    db.commit()
    return project.project_id


def save(db, pid, content, cycle):
    svc.save_files(db, pid, [FileContent(path=P, content=content)], cycle)
    db.commit()


def report(cycle, status="passed"):
    ok = status == "passed"
    return TestRunReport(
        cycle=cycle, passed=int(ok), failed=int(not ok), exit_code=int(not ok),
        results=[TestOutcome(name="test_a", req="R1", status=status)], coverage={"R1": "covered" if ok else "failing"},
    )


def test_every_change_is_a_new_version_with_its_cycle(db, pid):
    for content, cycle in [("first", 0), ("repair one", 1), ("repair three", 3)]:
        save(db, pid, content, cycle)
    assert [(f.version, f.repair_cycle, f.content) for f in svc.file_versions(db, pid)] == [
        (1, 0, "first"), (2, 1, "repair one"), (3, 3, "repair three"),
    ]
    assert svc.latest_files(db, pid) == {P: "repair three"}


def test_a_repeated_step_stores_nothing_twice(db, pid):
    save(db, pid, "first", 0)
    save(db, pid, "first again", 0)
    svc.save_tests(db, pid, [GeneratedTest(req="R1", name="test_old", code="x")])
    svc.save_tests(db, pid, [GeneratedTest(req="R1", name="test_a", code="x")])
    svc.save_run(db, pid, report(0, "failed"))
    svc.save_run(db, pid, report(0, "failed"))
    svc.save_repair(db, pid, 1, "ASSERTION", after_test_run=True)
    svc.save_repair(db, pid, 1, "ASSERTION", after_test_run=True)
    notice = RepairNotice(failure_class="ASSERTION", cycles=3, error_summary="e")
    svc.save_escalation(db, pid, notice)
    svc.save_escalation(db, pid, notice)
    db.commit()
    assert svc.latest_files(db, pid) == {P: "first again"} and len(svc.file_versions(db, pid)) == 1
    assert [t.name for t in svc.list_tests(db, pid)] == ["test_a"]
    assert db.query(TestRun).count() == db.query(TestResult).count() == 1
    assert len(svc.list_repairs(db, pid)) == 1
    assert db.query(Escalation).filter_by(kind=EscalationKind.REPAIR_FAILED.value).count() == 1
    assert RepairNotice.model_validate_json(svc.repair_notice(db, pid)) == notice


def test_a_repair_points_to_the_run_that_caused_it(db, pid):
    svc.save_tests(db, pid, [GeneratedTest(req="R1", name="test_a", code="x")])
    svc.save_run(db, pid, report(0, "failed"))
    svc.save_repair(db, pid, 1, "ASSERTION", after_test_run=True)
    svc.save_repair(db, pid, 2, "SECURITY_BLOCK", after_test_run=False)
    svc.close_repair(db, pid, 1)
    db.commit()
    first, second = svc.list_repairs(db, pid)
    assert first.run_id == svc.list_runs(db, pid)[0].run_id and first.resolved
    assert second.run_id is None and not second.resolved
    assert svc.list_results(db, first.run_id)["test_a"].status == "failed"


def test_workspace_has_only_the_given_files(tmp_path):
    ws = tmp_path / "ws"
    svc.write_workspace(ws, {"app/a.py": "1", "app/old.py": "2"})
    svc.write_workspace(ws, {"app/a.py": "3"})
    assert [p.name for p in ws.rglob("*.py")] == ["a.py"] and (ws / "app/a.py").read_text() == "3"
    with pytest.raises(ValueError, match="outside"):
        svc.write_workspace(ws, {"../evil.py": "x"})
    assert not (tmp_path / "evil.py").exists()
