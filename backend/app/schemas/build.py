"""Module M1 – Build and repair messages – owner: Muhammad Hammad – implements FR-OR-02 (SRDS Figure 5.3 note: ScanResult, RepairRequest)

The messages between the Orchestrator and the Developer Agent (M5), the QA/Repair Agent (M7) and
the Security Scanner (M8). They are stored in agent_messages; the result page reads the scan
results, the coverage and the repair requests from there (decisions D4 and D25).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.models import FailureClass
from app.schemas.architecture import ConfirmedRequirement, SpecContent

TestStatus = Literal["passed", "failed", "error"]
Coverage = Literal["covered", "partially covered", "failing", "uncovered"]


class FileContent(BaseModel):
    path: str
    content: str


# ---------------------------------------------------------------- Developer Agent
class GenerateRequest(BaseModel):
    spec: SpecContent
    requirements: list[ConfirmedRequirement]
    files: list[FileContent] = Field(min_length=1)  # skeleton files that the agent writes
    context: list[FileContent] = []  # fixed template files that the code uses


class RepairRequest(BaseModel):
    """What failed and which files may be changed (FR-DV-02, FR-QA-03)."""

    cycle: int = 0  # set by the Orchestrator: the repair cycle that this request starts
    failure_class: FailureClass
    error_summary: str
    failing_tests: list[str] = []
    implicated_files: list[str] = Field(min_length=1)


class RepairTask(BaseModel):
    """RepairRequest plus everything the Developer Agent needs to work on it."""

    request: RepairRequest
    spec: SpecContent
    requirements: list[ConfirmedRequirement]
    files: list[FileContent]  # current version of all files of the Developer Agent
    context: list[FileContent] = []
    failing_code: str = ""  # source of the failing tests
    guidance: str | None = None  # from the client (UC-06, later)


class DeveloperResult(BaseModel):
    files: list[FileContent] = Field(min_length=1)


# ---------------------------------------------------------------- Security Scanner
class Finding(BaseModel):
    test_id: str  # Bandit rule, for example B602
    severity: str  # LOW, MEDIUM or HIGH
    confidence: str
    path: str
    line: int
    message: str


class ScanResult(BaseModel):
    cycle: int
    blocked: bool  # at least one finding with high severity and high confidence (FR-SD-02)
    findings: list[Finding]


# ---------------------------------------------------------------- QA/Repair Agent
class TestsRequest(BaseModel):
    __test__ = False
    spec: SpecContent
    requirements: list[ConfirmedRequirement]


class GeneratedTest(BaseModel):
    req: str  # code of the requirement that the test verifies
    name: str
    code: str


class TestSuite(BaseModel):
    __test__ = False
    tests: list[GeneratedTest]
    uncovered: list[str] = []  # requirements for which no test was written


class RunRequest(BaseModel):
    cycle: int
    workspace: str
    tests: list[GeneratedTest]
    requirements: list[str]  # codes


class TestOutcome(BaseModel):
    __test__ = False
    name: str
    req: str
    status: TestStatus
    message: str | None = None


class TestRunReport(BaseModel):
    __test__ = False
    cycle: int
    passed: int
    failed: int
    exit_code: int
    timed_out: bool = False
    duration_s: float = 0
    results: list[TestOutcome]
    coverage: dict[str, Coverage]
    failure_class: FailureClass | None = None  # None: all tagged tests passed
    error_summary: str = ""
    trace: str = ""  # error output of the sandbox, used to find the files involved

    @property
    def all_passed(self) -> bool:
        return self.failed == 0 and self.exit_code == 0


class RepairNotice(BaseModel):
    """Orchestrator -> Client: the code still fails after the last repair (R4, R9)."""

    failure_class: FailureClass
    cycles: int
    error_summary: str
