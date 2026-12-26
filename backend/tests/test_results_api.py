"""Module M4 – API tests for the result page – owner: Muhammad Hammad – FR-UI-04 (UC-05 results, UC-07)

The build records are written directly, so these tests do not need the agents.
"""
import uuid

import pytest

from app.core.db import SessionLocal
from app.models import AgentMessage, Project, Requirement
from app.schemas.build import (
    FileContent, Finding, GeneratedTest, RepairNotice, RepairRequest, ScanResult, TestOutcome, TestRunReport,
)
from app.services import build as svc
from tests.conftest import register_and_login

P = "app/routers/appointments.py"


@pytest.fixture
def project(client):
    headers = register_and_login(client)
    p = client.post("/api/projects", json={"client_request": "A small clinic wants patients to book."}, headers=headers)
    return uuid.UUID(p.json()["project_id"]), headers


def log(db, pid, message):
    payload = {"type": type(message).__name__, **message.model_dump(mode="json")}
    db.add(AgentMessage(project_id=pid, sender="x", receiver="Orchestrator", payload=payload))
    db.flush()


def run(cycle, status):
    ok = status == "passed"
    return TestRunReport(
        cycle=cycle, passed=int(ok), failed=int(not ok), exit_code=int(not ok), duration_s=1.5,
        results=[TestOutcome(name="test_a", req="R1", status=status, message=None if ok else "assert 1 == 2")],
        coverage={"R1": "covered" if ok else "failing", "R2": "uncovered"},
        failure_class=None if ok else "ASSERTION",
    )


def build(pid, last_status, project_status):
    with SessionLocal() as db:
        for r in db.query(Requirement).filter_by(project_id=pid):
            if r.code not in ("R1", "R2"):
                db.query(svc.Escalation).filter_by(req_id=r.req_id).delete()
                db.delete(r)
        svc.save_files(db, pid, [FileContent(path=P, content="one")], 0)
        svc.save_tests(db, pid, [GeneratedTest(req="R1", name="test_a", code="def test_a(): ...")])
        finding = Finding(test_id="B105", severity="LOW", confidence="MEDIUM", path=P, line=3, message="Possible password")
        log(db, pid, ScanResult(cycle=0, blocked=False, findings=[finding]))
        first = run(0, "failed")
        log(db, pid, first)
        svc.save_run(db, pid, first)
        log(db, pid, RepairRequest(cycle=1, failure_class="ASSERTION", error_summary="assert 1 == 2", implicated_files=[P]))
        svc.save_repair(db, pid, 1, "ASSERTION", after_test_run=True)
        svc.save_files(db, pid, [FileContent(path=P, content="two")], 1)
        log(db, pid, ScanResult(cycle=1, blocked=False, findings=[]))
        second = run(1, last_status)
        log(db, pid, second)
        svc.save_run(db, pid, second)
        if last_status == "passed":
            svc.close_repair(db, pid, 1)
        else:
            svc.save_escalation(db, pid, RepairNotice(failure_class="ASSERTION", cycles=1, error_summary="assert 1 == 2"))
        db.get(Project, pid).status = project_status
        db.commit()


def test_results_after_one_repair(client, project):
    pid, headers = project
    build(pid, "passed", "BundleReady")
    r = client.get(f"/api/projects/{pid}/results", headers=headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["max_repair_cycles"] == 3 and d["notice"] is None
    assert [(x["code"], x["coverage"]) for x in d["requirements"]] == [("R1", "covered"), ("R2", "uncovered")]
    assert [(v["version"], v["repair_cycle"], v["content"]) for v in d["files"][0]["versions"]] == [(1, 0, "one"), (2, 1, "two")]
    assert [(x["cycle"], x["passed"], x["failed"], x["failure_class"]) for x in d["runs"]] == [(0, 0, 1, "ASSERTION"), (1, 1, 0, None)]
    assert d["runs"][0]["results"] == [{"name": "test_a", "req": "R1", "status": "failed", "message": "assert 1 == 2"}]
    assert d["repairs"] == [
        {"cycle": 1, "failure_class": "ASSERTION", "resolved": True, "error_summary": "assert 1 == 2", "changed_files": [P]}
    ]
    assert [len(s["findings"]) for s in d["scans"]] == [1, 0]


def test_repair_escalated_has_the_notice_and_the_coverage(client, project):
    pid, headers = project
    build(pid, "failed", "RepairEscalated")
    d = client.get(f"/api/projects/{pid}/results", headers=headers).json()
    assert d["notice"] == {"failure_class": "ASSERTION", "cycles": 1, "error_summary": "assert 1 == 2"}
    assert d["requirements"][0]["coverage"] == "failing" and d["repairs"][0]["resolved"] is False


def test_before_the_build_everything_is_empty(client, project):
    pid, headers = project
    d = client.get(f"/api/projects/{pid}/results", headers=headers).json()
    assert d["files"] == d["runs"] == d["scans"] == d["repairs"] == d["tests"] == []
    assert {r["coverage"] for r in d["requirements"]} == {None}


def test_other_clients_see_no_results(client, project):
    pid, _ = project
    other = register_and_login(client, "other@example.com")
    assert client.get(f"/api/projects/{pid}/results", headers=other).status_code == 404
    assert client.get(f"/api/projects/{pid}/results").status_code == 401


@pytest.mark.parametrize(
    "message, text",
    [
        (ScanResult(cycle=0, blocked=False, findings=[]), "Security scan: not blocked. 0 findings."),
        (run(0, "failed"), "0 passed, 1 failed. Failure class ASSERTION."),
        (run(1, "passed"), "1 passed, 0 failed."),
        (
            RepairRequest(cycle=2, failure_class="TIMEOUT", error_summary="e", implicated_files=[P]),
            f"Repair cycle 2 needed: TIMEOUT. Files: {P}.",
        ),
        (
            RepairNotice(failure_class="RUNTIME", cycles=3, error_summary="e"),
            "The code still fails after 3 repair cycles (RUNTIME).",
        ),
    ],
)
def test_the_log_has_simple_sentences(client, project, message, text):
    pid, headers = project
    with SessionLocal() as db:
        log(db, pid, message)
        db.commit()
    assert client.get(f"/api/projects/{pid}/progress", headers=headers).json()["log"][-1]["summary"] == text
