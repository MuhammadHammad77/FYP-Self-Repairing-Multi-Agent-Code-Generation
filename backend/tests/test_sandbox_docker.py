"""Module M6 – Docker Sandbox Runtime – owner: Muhammad Azeen Waqas – implements FR-SB-01..03

Real Docker tests for the sandbox runtime (M6). They start real containers."""
import docker
import pytest
from docker.errors import NotFound

from app.services.sandbox_runner import SandboxRunner

pytestmark = pytest.mark.docker

PY = ["python", "-c"]


@pytest.fixture
def workspace(tmp_path):
    return tmp_path


def _assert_removed(runner: SandboxRunner) -> None:
    assert runner.last_container_id
    with pytest.raises(NotFound):
        docker.from_env().containers.get(runner.last_container_id)


def test_runs_as_non_root_user(workspace):
    runner = SandboxRunner()
    result = runner.run(workspace, PY + ["import os; print(os.getuid(), os.getgid())"])
    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == "1000 1000"
    _assert_removed(runner)


def test_network_is_disabled(workspace):
    code = (
        "import socket\n"
        "s = socket.socket(); s.settimeout(3)\n"
        "try:\n"
        "    s.connect(('1.1.1.1', 53)); print('NETWORK OPEN')\n"
        "except OSError as e:\n"
        "    print('NO NETWORK')\n"
        "import os; print(sorted(os.listdir('/sys/class/net')))\n"
    )
    runner = SandboxRunner()
    result = runner.run(workspace, PY + [code])
    assert result.exit_code == 0, result.stderr
    assert "NO NETWORK" in result.stdout
    assert "['lo']" in result.stdout  # only the loopback interface exists
    assert runner.last_host_config["NetworkMode"] == "none"
    _assert_removed(runner)


def test_cpu_and_memory_limits_are_applied(workspace):
    code = (
        "print(open('/sys/fs/cgroup/memory.max').read().strip())\n"
        "print(open('/sys/fs/cgroup/cpu.max').read().strip())\n"
    )
    runner = SandboxRunner()
    result = runner.run(workspace, PY + [code])
    assert result.exit_code == 0, result.stderr
    memory_max, cpu_max = result.stdout.split("\n")[:2]
    assert memory_max == str(2 * 1024**3)  # 2 GB
    quota, period = cpu_max.split()
    assert int(quota) / int(period) == 2.0  # 2 CPU cores
    hc = runner.last_host_config
    assert hc["Memory"] == 2 * 1024**3
    assert hc["NanoCpus"] == 2_000_000_000
    assert "ALL" in hc["CapDrop"]


def test_only_workspace_is_mounted(workspace):
    (workspace / "hello.txt").write_text("from host", encoding="utf-8")
    runner = SandboxRunner()
    result = runner.run(workspace, PY + ["print(open('hello.txt').read())"])
    assert result.stdout.strip() == "from host"
    assert len(runner.last_mounts) == 1
    assert runner.last_mounts[0]["Destination"] == "/workspace"


def test_timeout_kills_container_and_removes_it(workspace):
    runner = SandboxRunner(timeout_s=3)
    result = runner.run(workspace, PY + ["import time; time.sleep(60)"])
    assert result.timed_out is True
    assert result.duration_s < 30
    _assert_removed(runner)


def test_pytest_junit_report_is_returned(workspace):
    (workspace / "test_sample.py").write_text(
        "def test_ok():\n    assert 1 + 1 == 2\n\n"
        "def test_fail():\n    assert 1 + 1 == 3\n",
        encoding="utf-8",
    )
    runner = SandboxRunner()
    result = runner.run(workspace, ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--junitxml=junit.xml"])
    assert result.exit_code == 1  # one test fails on purpose
    assert result.junit_report is not None
    assert 'tests="2"' in result.junit_report
    assert 'failures="1"' in result.junit_report
    _assert_removed(runner)
