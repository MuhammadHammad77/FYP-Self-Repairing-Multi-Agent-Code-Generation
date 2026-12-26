"""Module M4 – Web interface API: progress – owner: Muhammad Hammad – implements FR-UI-04 (UC-07; polling, decision D6)"""
from __future__ import annotations

from datetime import timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import get_visible_project
from app.core.db import get_db
from app.models import AgentMessage, PipelineStage, Project, utcnow
from app.schemas.requirements import LogEntry, ProgressOut

router = APIRouter(prefix="/api/projects/{project_id}", tags=["progress"])


def _count_n(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def _count(items: list, word: str) -> str:
    return _count_n(len(items), word)


def summarize(payload: dict) -> str:
    """One simple sentence per agent message for the log."""
    match payload["type"]:
        case "ExtractRequest":
            return f"Extract the requirements: 1 reference list and {payload['n_samples']} interpretations."
        case "ReExtractRequest":
            codes = ", ".join(a["code"] for a in payload["affected"])
            return f"Round {payload['round']}: extract {codes} again with the client's answers."
        case "ExtractionResult":
            parts = [f"{r['code']} {r['confidence']:.0%}" for r in payload["requirements"]]
            bad = f" ({payload['discarded']} invalid interpretations discarded)" if payload["discarded"] else ""
            return f"Confidence: {', '.join(parts)}{bad}."
        case "QuestionRequest":
            return f"Write a question about {payload['requirement']['code']}."
        case "ClarificationQuestion":
            return f"Question about {payload['code']}: {payload['question']}"
        case "DesignRequest":
            if payload["errors"]:
                return f"Correct the design: {_count(payload['errors'], 'error')}."
            return f"Design the application for {_count(payload['requirements'], 'requirement')}."
        case "SpecContent":
            table = payload["db_schema"]["tables"][0] if payload["db_schema"]["tables"] else {"name": "?", "columns": []}
            return (
                f"Design: table {table['name']} with {_count(table['columns'], 'column')}, "
                f"{_count(payload['api_contract']['endpoints'], 'API endpoint')}, {_count(payload['page_list'], 'page')}."
            )
        case "ValidationReport":
            if not payload["errors"]:
                return "The design follows the rules of the template."
            first = payload["errors"][0]
            return f"The design has {_count(payload['errors'], 'error')}. First: {first['where']}: {first['message']}"
        case "SkeletonReport":
            files = ", ".join(payload["developer"])
            return f"Skeleton written: {_count(payload['fixed'], 'fixed file')}. Files for the Developer Agent: {files}."
        case "GenerateRequest":
            return f"Write the code: {_count(payload['files'], 'file')} for {_count(payload['requirements'], 'requirement')}."
        case "DeveloperResult":
            return f"Code written: {', '.join(f['path'] for f in payload['files'])}."
        case "TestsRequest":
            return f"Write tests for {_count(payload['requirements'], 'requirement')}."
        case "TestSuite":
            missing = f" No test for {', '.join(payload['uncovered'])}." if payload["uncovered"] else ""
            return f"{_count(payload['tests'], 'test')} written.{missing}"
        case "ScanResult":
            if payload["blocked"]:
                return f"Security scan: blocked. {_count(payload['findings'], 'finding')}."
            return f"Security scan: not blocked. {_count(payload['findings'], 'finding')}."
        case "RunRequest":
            return f"Run {_count(payload['tests'], 'test')} in the sandbox (test run {payload['cycle'] + 1})."
        case "TestRunReport":
            failed = f" Failure class {payload['failure_class']}." if payload["failure_class"] else ""
            return f"{payload['passed']} passed, {payload['failed']} failed.{failed}"
        case "RepairRequest":
            files = ", ".join(payload["implicated_files"])
            return f"Repair cycle {payload['cycle']} needed: {payload['failure_class']}. Files: {files}."
        case "RepairTask":
            request = payload["request"]
            return f"Repair cycle {request['cycle']}: repair {', '.join(request['implicated_files'])}."
        case "RepairNotice":
            return f"The code still fails after {_count_n(payload['cycles'], 'repair cycle')} ({payload['failure_class']})."
        case "HaltNotice":
            return f"Pipeline halted in {payload['stage']}: {payload['reason']}"
    return payload["type"]


@router.get("/progress", response_model=ProgressOut)
def get_progress(project: Project = Depends(get_visible_project), db: Session = Depends(get_db)) -> ProgressOut:
    messages = list(
        db.scalars(
            select(AgentMessage)
            .where(AgentMessage.project_id == project.project_id)
            .order_by(AgentMessage.created_at, text("rowid"))  # rowid: same clock tick, keep the insert order
        )
    )
    error = None
    if project.status == PipelineStage.Halted.value:
        error = next((m.payload["reason"] for m in reversed(messages) if m.payload["type"] == "HaltNotice"), None)
    created = project.created_at.replace(tzinfo=timezone.utc)  # SQLite returns the time without a zone
    return ProgressOut(
        status=project.status,
        repair_cycle=project.repair_cycles_used,
        elapsed_s=int((utcnow() - created).total_seconds()),
        tokens_used=project.tokens_used,
        error=error,
        log=[
            LogEntry(
                time=m.created_at, sender=m.sender, receiver=m.receiver, type=m.payload["type"],
                summary=summarize(m.payload),
            )
            for m in messages
        ],
    )
