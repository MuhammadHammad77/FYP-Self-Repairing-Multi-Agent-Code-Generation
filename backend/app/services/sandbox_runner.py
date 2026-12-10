"""Module M6 – Docker Sandbox Runtime – owner: Muhammad Azeen Waqas – implements FR-SB-01..03

Docker sandbox runtime (M6): runs generated code in a fresh, isolated container.

Rules from the SRDS (FR-SB-01..03, NFR 4.2.1):
- a fresh container for every run, removed afterwards;
- network disabled, non-root user, 2 CPU cores, 2 GB memory, 300-second timeout;
- only the project workspace is mounted;
- returns stdout, stderr, exit code and the JUnit report.
"""
from __future__ import annotations

import time
from pathlib import Path

import docker
from docker.errors import DockerException

from app.core.config import settings
from app.schemas.sandbox import SandboxResult

WORKDIR_IN_CONTAINER = "/workspace"
JUNIT_FILE = "junit.xml"


class SandboxError(RuntimeError):
    """Docker itself failed (infrastructure error). Not a repair cycle: the pipeline halts."""


class SandboxRunner:
    def __init__(
        self,
        image: str | None = None,
        timeout_s: int | None = None,
        cpus: float | None = None,
        memory: str | None = None,
    ) -> None:
        self.image = image or settings.sandbox_image
        self.timeout_s = timeout_s or settings.sandbox_timeout_s
        self.cpus = cpus or settings.sandbox_cpus
        self.memory = memory or settings.sandbox_memory
        self.last_container_id: str | None = None  # kept so tests can check it was removed
        self.last_host_config: dict = {}  # limits Docker really applied (for tests and logs)
        self.last_mounts: list = []

    def _client(self) -> docker.DockerClient:
        try:
            client = docker.from_env()
            client.ping()
            return client
        except DockerException as exc:  # Docker Desktop not running, etc.
            raise SandboxError(f"Docker is not reachable: {exc}") from exc

    def run(self, workspace: Path, command: list[str]) -> SandboxResult:
        """Run `command` inside a fresh container with `workspace` mounted at /workspace."""
        workspace = Path(workspace).resolve()
        if not workspace.is_dir():
            raise SandboxError(f"Workspace does not exist: {workspace}")
        junit_path = workspace / JUNIT_FILE
        if junit_path.exists():
            junit_path.unlink()  # never report an old JUnit file

        client = self._client()
        container = None
        started = time.monotonic()
        timed_out = False
        try:
            container = client.containers.create(
                self.image,
                command=command,
                working_dir=WORKDIR_IN_CONTAINER,
                user="1000:1000",
                network_disabled=True,
                network_mode="none",
                nano_cpus=int(self.cpus * 1_000_000_000),
                mem_limit=self.memory,
                memswap_limit=self.memory,  # no extra swap above the memory limit
                pids_limit=256,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                volumes={str(workspace): {"bind": WORKDIR_IN_CONTAINER, "mode": "rw"}},
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.last_container_id = container.id
            container.start()
            container.reload()
            self.last_host_config = container.attrs.get("HostConfig", {})
            self.last_mounts = container.attrs.get("Mounts", [])
            try:
                status = container.wait(timeout=self.timeout_s)
                exit_code = int(status.get("StatusCode", -1))
            except Exception:  # read timeout from the Docker API = our time limit was hit
                timed_out = True
                try:
                    container.kill()
                except DockerException:
                    pass
                exit_code = -1
            stdout = container.logs(stdout=True, stderr=False).decode("utf-8", "replace")
            stderr = container.logs(stdout=False, stderr=True).decode("utf-8", "replace")
        except DockerException as exc:
            raise SandboxError(f"Sandbox run failed: {exc}") from exc
        finally:
            if container is not None:
                try:
                    container.remove(force=True)
                except DockerException:
                    pass

        junit = junit_path.read_text(encoding="utf-8") if junit_path.exists() else None
        return SandboxResult(
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            junit_report=junit,
            timed_out=timed_out,
            duration_s=round(time.monotonic() - started, 2),
        )
