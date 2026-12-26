"""Module M1 – Build records – owner: Muhammad Hammad – implements FR-DV-03 (storage), FR-OR-03, FR-OR-05

Reads and writes code_files, test_cases, test_runs, test_results and repair_cycles. Only the
Orchestrator calls the functions that write. A step that runs again after a server restart
replaces its own rows, so nothing is stored twice.
"""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import CodeFile, Escalation, EscalationKind, RepairCycle, Requirement, TestCase, TestResult, TestRun
from app.schemas.build import FileContent, GeneratedTest, RepairNotice, TestRunReport
from app.services.architecture import SKELETON_VERSION


# ---------------------------------------------------------------- code files
def file_versions(db: Session, project_id: uuid.UUID) -> list[CodeFile]:
    return list(
        db.scalars(select(CodeFile).where(CodeFile.project_id == project_id).order_by(CodeFile.path, CodeFile.version))
    )


def latest_files(db: Session, project_id: uuid.UUID) -> dict[str, str]:
    """path -> content of the newest version."""
    return {f.path: f.content for f in file_versions(db, project_id)}


def save_files(db: Session, project_id: uuid.UUID, files: list[FileContent], cycle: int) -> None:
    """A new version of every file (FR-DV-03). Version 0 is the skeleton."""
    for f in files:
        rows = list(
            db.scalars(
                select(CodeFile)
                .where(CodeFile.project_id == project_id, CodeFile.path == f.path)
                .order_by(CodeFile.version)
            )
        )
        same_step = [r for r in rows if r.version > SKELETON_VERSION and r.repair_cycle == cycle]
        if same_step:
            same_step[-1].content = f.content
        else:
            version = rows[-1].version + 1 if rows else 1
            db.add(CodeFile(project_id=project_id, path=f.path, content=f.content, version=version, repair_cycle=cycle))
    db.flush()  # sessions here do not flush by themselves


def write_workspace(workspace: Path, files: dict[str, str]) -> None:
    """Fresh workspace with exactly these files, so nothing of an earlier run can change the next one."""
    shutil.rmtree(workspace, ignore_errors=True)  # only generated files; a file that is open in an editor stays
    root = workspace.resolve()
    for path, content in files.items():
        target = (root / path).resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"The path '{path}' is outside the workspace.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- tests
def _test_rows(db: Session, project_id: uuid.UUID) -> list[tuple[TestCase, str]]:
    query = (
        select(TestCase, Requirement.code)
        .join(Requirement, Requirement.req_id == TestCase.req_id)
        .where(Requirement.project_id == project_id)
        .order_by(TestCase.name)
    )
    return [(t, code) for t, code in db.execute(query)]


def list_tests(db: Session, project_id: uuid.UUID) -> list[GeneratedTest]:
    return [GeneratedTest(req=code, name=t.name, code=t.code) for t, code in _test_rows(db, project_id)]


def save_tests(db: Session, project_id: uuid.UUID, tests: list[GeneratedTest]) -> None:
    for old, _ in _test_rows(db, project_id):
        db.delete(old)
    db.flush()
    ids = dict(db.execute(select(Requirement.code, Requirement.req_id).where(Requirement.project_id == project_id)).all())
    db.add_all(TestCase(req_id=ids[t.req], name=t.name, code=t.code) for t in tests)
    db.flush()


# ---------------------------------------------------------------- runs and repairs
def list_runs(db: Session, project_id: uuid.UUID) -> list[TestRun]:
    return list(db.scalars(select(TestRun).where(TestRun.project_id == project_id).order_by(TestRun.cycle)))


def save_run(db: Session, project_id: uuid.UUID, report: TestRunReport) -> None:
    for old in list_runs(db, project_id):
        if old.cycle == report.cycle:
            db.execute(delete(TestResult).where(TestResult.run_id == old.run_id))
            db.delete(old)
    db.flush()
    run = TestRun(
        project_id=project_id, cycle=report.cycle, passed=report.passed, failed=report.failed, exit_code=report.exit_code
    )
    db.add(run)
    db.flush()
    ids = {t.name: t.test_id for t, _ in _test_rows(db, project_id)}
    db.add_all(TestResult(run_id=run.run_id, test_id=ids[r.name], status=r.status, message=r.message) for r in report.results)
    db.flush()


def list_results(db: Session, run_id: uuid.UUID) -> dict[str, TestResult]:
    """test name -> result"""
    query = select(TestCase.name, TestResult).join(TestResult, TestResult.test_id == TestCase.test_id)
    return dict(db.execute(query.where(TestResult.run_id == run_id)).all())


def list_repairs(db: Session, project_id: uuid.UUID) -> list[RepairCycle]:
    return list(db.scalars(select(RepairCycle).where(RepairCycle.project_id == project_id).order_by(RepairCycle.cycle)))


def save_repair(db: Session, project_id: uuid.UUID, cycle: int, failure_class: str, after_test_run: bool) -> None:
    """after_test_run=False: a blocking scan caused the repair, so there is no test run (Figure 5.4)."""
    db.execute(delete(RepairCycle).where(RepairCycle.project_id == project_id, RepairCycle.cycle == cycle))
    run_id = None
    if after_test_run:
        run_id = next(r.run_id for r in list_runs(db, project_id) if r.cycle == cycle - 1)
    db.add(RepairCycle(project_id=project_id, run_id=run_id, cycle=cycle, failure_class=failure_class))
    db.flush()


def close_repair(db: Session, project_id: uuid.UUID, cycle: int) -> None:
    """The problem that started this repair cycle is gone."""
    for r in list_repairs(db, project_id):
        if r.cycle == cycle:
            r.resolved = True


def save_escalation(db: Session, project_id: uuid.UUID, notice: RepairNotice) -> None:
    db.execute(
        delete(Escalation).where(
            Escalation.project_id == project_id,
            Escalation.kind == EscalationKind.REPAIR_FAILED.value,
            Escalation.answer.is_(None),
        )
    )
    db.add(
        Escalation(project_id=project_id, kind=EscalationKind.REPAIR_FAILED.value, question=notice.model_dump_json())
    )
    db.flush()


def repair_notice(db: Session, project_id: uuid.UUID) -> str | None:
    """RepairNotice (JSON) of the open repair escalation."""
    return db.scalars(
        select(Escalation.question).where(
            Escalation.project_id == project_id,
            Escalation.kind == EscalationKind.REPAIR_FAILED.value,
            Escalation.answer.is_(None),
        )
    ).first()
