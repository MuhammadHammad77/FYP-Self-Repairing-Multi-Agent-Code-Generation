"""Module M6 – Docker Sandbox Runtime – owner: Muhammad Azeen Waqas – implements FR-SB-01..03

Pydantic messages of the sandbox runtime (SRDS Figure 5.3: SandboxResult)."""
from pydantic import BaseModel, Field


class SandboxResult(BaseModel):
    """What one sandbox run returns (FR-SB-03)."""

    stdout: str = ""
    stderr: str = ""
    exit_code: int
    junit_report: str | None = None  # content of the JUnit XML file, if the run wrote one
    timed_out: bool = False  # True when the run hit the time limit (recorded as TIMEOUT)
    duration_s: float = Field(ge=0)
