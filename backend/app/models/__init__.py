"""Shared base – Platform database tables – owner: Muhammad Hammad – SRDS Section 5.3, Figure 5.4

Exactly the 18 tables of the entity relationship diagram (Figure 5.4), with the same
table names, column names, types, keys and relationships. The enumerations are the
«enumeration» classes of the class diagram (Figure 5.3).
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- enumerations (Figure 5.3)
class Role(str, enum.Enum):
    CLIENT = "CLIENT"
    ADMIN = "ADMIN"


class AppType(str, enum.Enum):
    BOOKING = "BOOKING"
    INVENTORY = "INVENTORY"


class RunConfig(str, enum.Enum):
    FULL = "FULL"
    NO_ESCALATION = "NO_ESCALATION"
    NO_REPAIR = "NO_REPAIR"
    SINGLE_AGENT = "SINGLE_AGENT"


class ReqStatus(str, enum.Enum):
    EXTRACTED = "EXTRACTED"
    ESCALATED = "ESCALATED"
    ASSUMED = "ASSUMED"
    CONFIRMED = "CONFIRMED"


class EscalationKind(str, enum.Enum):
    CLARIFY = "CLARIFY"
    REPAIR_FAILED = "REPAIR_FAILED"


class FailureClass(str, enum.Enum):
    SYNTAX_IMPORT = "SYNTAX_IMPORT"
    DEPENDENCY = "DEPENDENCY"
    RUNTIME = "RUNTIME"
    ASSERTION = "ASSERTION"
    TIMEOUT = "TIMEOUT"
    SECURITY_BLOCK = "SECURITY_BLOCK"


class PipelineStage(str, enum.Enum):
    """States of the project lifecycle (Figure 5.15)."""

    Submitted = "Submitted"
    ExtractingRequirements = "ExtractingRequirements"
    AwaitingEscalationAnswer = "AwaitingEscalationAnswer"
    AwaitingConfirmation = "AwaitingConfirmation"
    Designing = "Designing"
    GeneratingCode = "GeneratingCode"
    GeneratingTests = "GeneratingTests"
    SecurityScanning = "SecurityScanning"
    Testing = "Testing"
    Repairing = "Repairing"
    RepairEscalated = "RepairEscalated"
    BundleReady = "BundleReady"
    PartiallyCompleted = "PartiallyCompleted"
    Aborted = "Aborted"
    Halted = "Halted"


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


# ---------------------------------------------------------------- users and settings
class User(Base):
    __tablename__ = "users"
    user_id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False, default=Role.CLIENT.value)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    projects: Mapped[list[Project]] = relationship(back_populates="owner")


class Settings(Base):
    __tablename__ = "settings"
    settings_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    n_samples: Mapped[int] = mapped_column(Integer, nullable=False)
    max_repair_cycles: Mapped[int] = mapped_column(Integer, nullable=False)
    sandbox_timeout_s: Mapped[int] = mapped_column(Integer, nullable=False)
    token_budget: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)


# ---------------------------------------------------------------- evaluation (UC-10, later)
class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    eval_run_id: Mapped[uuid.UUID] = _uuid_pk()
    started_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    config: Mapped[str] = mapped_column(String, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class BenchmarkSpec(Base):
    __tablename__ = "benchmark_specs"
    spec_id: Mapped[uuid.UUID] = _uuid_pk()
    name: Mapped[str] = mapped_column(String, nullable=False)
    app_type: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    scripted_answers: Mapped[dict] = mapped_column(JSON, nullable=False)
    acceptance_tests: Mapped[str] = mapped_column(Text, nullable=False)


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    result_id: Mapped[uuid.UUID] = _uuid_pk()
    eval_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evaluation_runs.eval_run_id"), nullable=False)
    spec_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("benchmark_specs.spec_id"), nullable=False)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.project_id"), nullable=True, unique=True
    )
    build_success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    acceptance_pass_rate: Mapped[float] = mapped_column(Float, nullable=False)
    requirement_coverage: Mapped[float] = mapped_column(Float, nullable=False)
    coverage_accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    useful_question_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    repair_cycles: Mapped[int] = mapped_column(Integer, nullable=False)
    questions: Mapped[int] = mapped_column(Integer, nullable=False)
    time_s: Mapped[float] = mapped_column(Float, nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    cost: Mapped[float] = mapped_column(Float, nullable=False)


# ---------------------------------------------------------------- project and its parts
class Project(Base):
    __tablename__ = "projects"
    project_id: Mapped[uuid.UUID] = _uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.user_id"), nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    app_type: Mapped[str] = mapped_column(String, nullable=False)
    client_request: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default=PipelineStage.Submitted.value)
    config: Mapped[str] = mapped_column(String, nullable=False, default=RunConfig.FULL.value)
    repair_cycles_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    guidance_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    owner: Mapped[User] = relationship(back_populates="projects")


class Requirement(Base):
    __tablename__ = "requirements"
    __table_args__ = (UniqueConstraint("project_id", "code"),)
    req_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    code: Mapped[str] = mapped_column(String, nullable=False)  # R1, R2, ...
    text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default=ReqStatus.EXTRACTED.value)
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Interpretation(Base):
    __tablename__ = "interpretations"
    interp_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    sample_no: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[dict] = mapped_column(JSON, nullable=False)


class Escalation(Base):
    __tablename__ = "escalations"
    escalation_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    req_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("requirements.req_id"), nullable=True)
    kind: Mapped[str] = mapped_column(String, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    answered_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.user_id"), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ArchitectureSpec(Base):
    __tablename__ = "architecture_specs"
    spec_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False, unique=True)
    db_schema: Mapped[dict] = mapped_column(JSON, nullable=False)
    api_contract: Mapped[dict] = mapped_column(JSON, nullable=False)
    page_list: Mapped[list] = mapped_column(JSON, nullable=False)


class StagingBundle(Base):
    __tablename__ = "staging_bundles"
    bundle_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False, unique=True)
    archive_path: Mapped[str] = mapped_column(String, nullable=False)
    demo_url: Mapped[str | None] = mapped_column(String, nullable=True)


class CodeFile(Base):
    __tablename__ = "code_files"
    __table_args__ = (UniqueConstraint("project_id", "path", "version"),)
    file_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    path: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    repair_cycle: Mapped[int] = mapped_column(Integer, nullable=False)


class TestCase(Base):
    __tablename__ = "test_cases"
    __test__ = False  # not a pytest test class
    test_id: Mapped[uuid.UUID] = _uuid_pk()
    req_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("requirements.req_id"), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)


class TestRun(Base):
    __tablename__ = "test_runs"
    __test__ = False
    run_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    cycle: Mapped[int] = mapped_column(Integer, nullable=False)
    passed: Mapped[int] = mapped_column(Integer, nullable=False)
    failed: Mapped[int] = mapped_column(Integer, nullable=False)
    exit_code: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class TestResult(Base):
    __tablename__ = "test_results"
    __test__ = False
    __table_args__ = (UniqueConstraint("run_id", "test_id"),)
    result_id: Mapped[uuid.UUID] = _uuid_pk()
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("test_runs.run_id"), nullable=False)
    test_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("test_cases.test_id"), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)


class RepairCycle(Base):
    __tablename__ = "repair_cycles"
    repair_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    # NULL when the repair was triggered by a blocking security scan (SECURITY_BLOCK), not a test run
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("test_runs.run_id"), nullable=True, unique=True)
    cycle: Mapped[int] = mapped_column(Integer, nullable=False)
    failure_class: Mapped[str] = mapped_column(String, nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class AgentMessage(Base):
    __tablename__ = "agent_messages"
    message_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    sender: Mapped[str] = mapped_column(String, nullable=False)
    receiver: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


class LLMCall(Base):
    __tablename__ = "llm_calls"
    call_id: Mapped[uuid.UUID] = _uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("projects.project_id"), nullable=False)
    agent: Mapped[str] = mapped_column(String, nullable=False)
    tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    cost: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)


__all__ = [
    "Role", "AppType", "RunConfig", "ReqStatus", "EscalationKind", "FailureClass", "PipelineStage",
    "User", "Settings", "EvaluationRun", "BenchmarkSpec", "EvaluationResult", "Project",
    "Requirement", "Interpretation", "Escalation", "ArchitectureSpec", "StagingBundle",
    "CodeFile", "TestCase", "TestRun", "TestResult", "RepairCycle", "AgentMessage", "LLMCall",
]
