"""Module M4 – Web interface API: results – owner: Muhammad Hammad – implements FR-UI-04 (UC-05 results, UC-07)

One answer with everything the Result page shows: files with versions, security scans, test runs
with the coverage per requirement, and repair cycles.
"""
from __future__ import annotations

from itertools import groupby

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_visible_project
from app.core.db import get_db
from app.models import AgentMessage, PipelineStage, Project
from app.models import Settings as SettingsRow
from app.schemas.build import RepairNotice, RepairRequest, ScanResult, TestOutcome, TestRunReport
from app.schemas.results import (
    FileVersion,
    RequirementCoverage,
    ResultFile,
    ResultRepair,
    ResultRun,
    ResultsOut,
)
from app.services import build as build_svc
from app.services import requirements as req_svc

router = APIRouter(prefix="/api/projects/{project_id}", tags=["results"])


def _messages(db: Session, project: Project, type_: str) -> dict[int, dict]:
    """cycle -> newest message of this type (a step repeated after a restart logs its message again)."""
    rows = db.scalars(
        select(AgentMessage)
        .where(AgentMessage.project_id == project.project_id)
        .order_by(AgentMessage.created_at, text("rowid"))
    )
    return {m.payload["cycle"]: m.payload for m in rows if m.payload["type"] == type_}


@router.get("/results", response_model=ResultsOut)
def get_results(project: Project = Depends(get_visible_project), db: Session = Depends(get_db)) -> ResultsOut:
    pid = project.project_id
    versions = build_svc.file_versions(db, pid)
    tests = build_svc.list_tests(db, pid)
    req_of = {t.name: t.req for t in tests}
    reports = {c: TestRunReport.model_validate(p) for c, p in _messages(db, project, "TestRunReport").items()}
    requests = {c: RepairRequest.model_validate(p) for c, p in _messages(db, project, "RepairRequest").items()}

    runs = []
    for run in build_svc.list_runs(db, pid):
        report = reports[run.cycle]
        runs.append(
            ResultRun(
                cycle=run.cycle,
                passed=run.passed,
                failed=run.failed,
                exit_code=run.exit_code,
                created_at=run.created_at,
                timed_out=report.timed_out,
                duration_s=report.duration_s,
                failure_class=report.failure_class,
                coverage=report.coverage,
                results=[
                    TestOutcome(name=name, req=req_of[name], status=r.status, message=r.message)
                    for name, r in sorted(build_svc.list_results(db, run.run_id).items())
                ],
            )
        )
    coverage = runs[-1].coverage if runs else {}

    notice = None
    if project.status == PipelineStage.RepairEscalated.value and (found := build_svc.repair_notice(db, pid)):
        notice = RepairNotice.model_validate_json(found)

    return ResultsOut(
        max_repair_cycles=db.get(SettingsRow, 1).max_repair_cycles,
        requirements=[
            RequirementCoverage(code=r.code, text=r.text, coverage=coverage.get(r.code))
            for r in req_svc.list_requirements(db, pid)
        ],
        files=[
            ResultFile(
                path=path,
                versions=[FileVersion(version=v.version, repair_cycle=v.repair_cycle, content=v.content) for v in group],
            )
            for path, group in groupby(versions, key=lambda f: f.path)
        ],
        tests=tests,
        scans=[ScanResult.model_validate(p) for _, p in sorted(_messages(db, project, "ScanResult").items())],
        runs=runs,
        repairs=[
            ResultRepair(
                cycle=r.cycle,
                failure_class=r.failure_class,
                resolved=r.resolved,
                error_summary=requests[r.cycle].error_summary if r.cycle in requests else "",
                changed_files=[v.path for v in versions if v.version > 1 and v.repair_cycle == r.cycle],
            )
            for r in build_svc.list_repairs(db, pid)
        ],
        notice=notice,
    )
