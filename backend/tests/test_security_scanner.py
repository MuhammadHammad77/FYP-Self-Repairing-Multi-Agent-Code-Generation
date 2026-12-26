"""Module M8 – tests for the security scanner – owner: Muhammad Azeen Waqas – FR-SD-01, FR-SD-02 (runs the real Bandit)"""
import pytest

from app.services import security_scanner
from app.services.security_scanner import ScannerError, SecurityScanner

HIGH = "import subprocess\n\n\ndef run(cmd):\n    return subprocess.run(cmd, shell=True)\n"
MEDIUM = "def run(text):\n    return eval(text)\n"
ASSERT = "def test_a():\n    assert 1 == 1\n"


def scan(tmp_path, files, cycle=0):
    for path, text in files.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    return SecurityScanner().scan(tmp_path, cycle)


def test_clean_code_is_not_blocked(tmp_path):
    r = scan(tmp_path, {"app/main.py": "x = 1\n", "tests/test_a.py": ASSERT}, cycle=2)
    assert (r.cycle, r.blocked, r.findings) == (2, False, [])


def test_high_severity_and_high_confidence_blocks(tmp_path):
    r = scan(tmp_path, {"app/routers/a.py": HIGH})
    assert r.blocked
    [f] = [f for f in r.findings if f.severity == "HIGH"]
    assert (f.test_id, f.confidence, f.path, f.line) == ("B602", "HIGH", "app/routers/a.py", 5)


def test_a_smaller_finding_is_reported_but_does_not_block(tmp_path):
    r = scan(tmp_path, {"app/a.py": MEDIUM})
    assert not r.blocked and [(f.test_id, f.severity) for f in r.findings] == [("B307", "MEDIUM")]


def test_a_nosec_comment_does_not_switch_the_scan_off(tmp_path):
    assert scan(tmp_path, {"app/a.py": HIGH.replace("shell=True)", "shell=True)  # nosec")}).blocked


def test_generated_files_and_settings_cannot_change_bandit(tmp_path):
    files = {"json.py": "raise SystemExit(1)\n", "bandit.py": "raise SystemExit(1)\n", ".bandit": "[bandit]\nskips: B602\n", "app/a.py": HIGH}
    assert scan(tmp_path, files).blocked


def test_code_with_a_syntax_error_does_not_stop_the_scanner(tmp_path):
    assert not scan(tmp_path, {"app/a.py": "def broken(:\n"}).blocked  # the test run reports it as SYNTAX_IMPORT


def test_a_broken_scanner_is_a_platform_error(tmp_path, monkeypatch):
    monkeypatch.setattr(security_scanner.sys, "executable", str(tmp_path / "no_python.exe"))
    with pytest.raises(ScannerError, match="security scan failed"):
        scan(tmp_path, {"app/a.py": "x = 1\n"})
