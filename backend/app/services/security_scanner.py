"""Module M8 – Security Scanner – owner: Muhammad Azeen Waqas – implements FR-SD-01, FR-SD-02 (SRDS Figure 5.3: SecurityScanner)

Runs Bandit on the Python files of a workspace. Bandit only reads the code and never starts it, so
it can run outside the sandbox. A finding with high severity and high confidence blocks the test run.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from app.schemas.build import Finding, ScanResult

SCAN_TIMEOUT_S = 60


class ScannerError(RuntimeError):
    """Bandit itself failed (platform error -> Halted)."""


class SecurityScanner:
    def scan(self, workspace: Path, cycle: int = 0) -> ScanResult:
        root = Path(workspace).resolve()
        # -I: Python ignores the current folder, so generated files cannot replace modules of Bandit.
        # --ignore-nosec: generated code cannot switch the check off with a comment.
        # --ini with an empty file: a .bandit file in the workspace is not used.
        command = [sys.executable, "-I", "-m", "bandit", "-r", str(root), "-f", "json", "-q"]
        command += ["--ignore-nosec", "--exit-zero", "--ini", os.devnull]
        try:
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", timeout=SCAN_TIMEOUT_S)
            report = json.loads(done.stdout)
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            raise ScannerError(f"The security scan failed ({type(exc).__name__}).") from exc
        if done.returncode != 0:
            raise ScannerError(f"The security scan failed (exit code {done.returncode}).")
        findings = [
            Finding(
                test_id=r["test_id"],
                severity=r["issue_severity"],
                confidence=r["issue_confidence"],
                path=Path(r["filename"]).resolve().relative_to(root).as_posix(),
                line=r["line_number"],
                message=r["issue_text"],
            )
            for r in report["results"]
            if not (r["test_id"] == "B101" and "tests" in Path(r["filename"]).parts)  # assert is normal in tests
        ]
        return ScanResult(cycle=cycle, blocked=any(is_blocking(f) for f in findings), findings=findings)


def is_blocking(f: Finding) -> bool:
    return f.severity == "HIGH" and f.confidence == "HIGH"
