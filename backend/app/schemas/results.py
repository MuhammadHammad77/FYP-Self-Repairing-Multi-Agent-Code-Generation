"""Module M4 – Result page API schemas – owner: Muhammad Hammad – implements FR-UI-04 (UC-07, UC-05 results)"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.build import Coverage, GeneratedTest, RepairNotice, ScanResult, TestOutcome


class FileVersion(BaseModel):
    version: int  # 0 = skeleton of the template engine
    repair_cycle: int
    content: str


class ResultFile(BaseModel):
    path: str
    versions: list[FileVersion]  # oldest first


class ResultRun(BaseModel):
    cycle: int
    passed: int
    failed: int
    exit_code: int
    created_at: datetime
    timed_out: bool
    duration_s: float
    failure_class: str | None
    coverage: dict[str, Coverage]
    results: list[TestOutcome]


class ResultRepair(BaseModel):
    cycle: int
    failure_class: str
    resolved: bool
    error_summary: str
    changed_files: list[str]


class RequirementCoverage(BaseModel):
    code: str
    text: str
    coverage: Coverage | None  # of the newest test run; None: no test run yet


class ResultsOut(BaseModel):
    max_repair_cycles: int
    requirements: list[RequirementCoverage]
    files: list[ResultFile]
    tests: list[GeneratedTest]
    scans: list[ScanResult]
    runs: list[ResultRun]
    repairs: list[ResultRepair]
    notice: RepairNotice | None  # set when the project is RepairEscalated
