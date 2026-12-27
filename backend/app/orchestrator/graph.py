"""Module M1 – Orchestrator – owner: Muhammad Hammad – implements FR-OR-01..08, FR-AR-03, FR-QA-04..06, FR-SD-01 (SRDS 5.5, 5.6)

A LangGraph state machine. The nodes are the states of Figure 5.15 plus two small internal
steps (AskClient writes the questions, ResolveByMajority marks requirements as assumed).

- The state is saved in a SQLite checkpoint after every step, so a run continues after a restart.
- In AwaitingEscalationAnswer and AwaitingConfirmation the graph stops (interrupt) until the
  client has answered or confirmed. The answers are in the database, not in the checkpoint.
- After the design: code, tests, scan, sandbox run, and at most three repairs (Repairing goes back
  to SecurityScanning). The limit is checked before a repair, so the last repair is always tested.
- A step that fails writes `error` to the state and the graph goes to Halted (rule R13).
- Pipelines run in background threads: three at the same time, the others wait (NFR 4.1.5).
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.agents.architect_agent import ArchitectAgent
from app.agents.base_agent import AgentError
from app.agents.developer_agent import DeveloperAgent
from app.agents.qa_repair_agent import TEST_FILE, QARepairAgent, test_file
from app.agents.requirements_agent import RequirementsAgent
from app.core.config import settings
from app.core.db import SessionLocal
from app.models import AgentMessage, Escalation, FailureClass, PipelineStage, Project, Requirement, User
from app.models import Settings as SettingsRow
from app.orchestrator.routing import (
    Route,
    escalation_gate,
    halt,
    low_agreement,
    resolve_by_majority,
    route_after_scan,
    route_after_tests,
)
from app.orchestrator.state import PipelineState, initial_state
from app.schemas.architecture import (
    ConfirmedRequirement,
    DesignRequest,
    SkeletonReport,
    SpecContent,
    SpecError,
    ValidationReport,
)
from app.schemas.build import (
    FileContent,
    GenerateRequest,
    RepairNotice,
    RepairRequest,
    RepairTask,
    RunRequest,
    ScanResult,
    TestRunReport,
    TestsRequest,
)
from app.schemas.messages import (
    NOT_NEEDED_OPTION,
    AffectedRequirement,
    ExtractRequest,
    HaltNotice,
    QuestionRequest,
    ReExtractRequest,
    ScoredRequirement,
)
from app.services import architecture as arch_svc
from app.services import build as build_svc
from app.services import projects as project_svc
from app.services import requirements as req_svc
from app.services.llm_client import LLMClient, LLMError
from app.services.sandbox_runner import SandboxError, SandboxRunner
from app.services.security_scanner import ScannerError, SecurityScanner
from app.services.template_engine import TemplateEngine

logger = logging.getLogger("app.orchestrator")

S = PipelineStage
ASK_CLIENT = "AskClient"
RESOLVE = "ResolveByMajority"
RUNNING_STAGES = tuple(
    s.value
    for s in (
        S.ExtractingRequirements, S.Designing, S.GeneratingCode, S.GeneratingTests, S.SecurityScanning, S.Testing,
        S.Repairing,
    )
)
CONTEXT_FILES = ("app/db.py", "app/auth.py")  # fixed template files that the generated code uses
# Projects that an older version of the program finished in this stage continue after this step.
CONTINUE_AFTER = {
    S.Designing.value: S.AwaitingConfirmation.value,
    S.GeneratingCode.value: S.Designing.value,
}
MAX_PARALLEL_PIPELINES = 3


class WrongStage(Exception):
    """The request does not fit the current stage of the project."""


def _pid(state: PipelineState) -> uuid.UUID:
    return uuid.UUID(state["project_id"])


def _guarded(
    step: Callable[[PipelineState], dict], stage: PipelineStage | None = None
) -> Callable[[PipelineState], dict]:
    """Rule R13: turn any failure of a step into `error`, so the graph routes to Halted.

    With `stage` the project first moves into this stage, so the client sees what is running.
    """

    def run(state: PipelineState) -> dict:
        try:
            if stage:
                with SessionLocal() as db:
                    db.get(Project, _pid(state)).status = stage.value
                    db.commit()
            return {"stage": stage.value, **step(state)} if stage else step(state)
        except (LLMError, AgentError, SandboxError, ScannerError) as exc:
            return {"stage": stage.value, "error": str(exc)} if stage else {"error": str(exc)}
        except Exception as exc:  # platform error: details go to the server log only
            logger.exception("Step failed in project %s", state["project_id"])
            error = f"Unexpected platform error ({type(exc).__name__})."
            return {"stage": stage.value, "error": error} if stage else {"error": error}

    return run


class Orchestrator:
    def __init__(
        self,
        checkpoint_path: str | None = None,
        llm_factory: Callable[[], LLMClient] = LLMClient,
        inline: bool | None = None,
        sandbox_factory: Callable[[int], SandboxRunner] | None = None,
    ) -> None:
        self._conn = sqlite3.connect(checkpoint_path or settings.checkpoint_path, check_same_thread=False)
        self._llm_factory = llm_factory
        self._sandbox_factory = sandbox_factory or (lambda timeout_s: SandboxRunner(timeout_s=timeout_s))
        self._inline = settings.pipeline_inline if inline is None else inline
        self._pool = ThreadPoolExecutor(MAX_PARALLEL_PIPELINES, thread_name_prefix="pipeline")
        self._locks: defaultdict[uuid.UUID, threading.Lock] = defaultdict(threading.Lock)
        self.graph = self._build().compile(checkpointer=SqliteSaver(self._conn))

    def close(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)
        self._conn.close()

    # ================================================================ graph
    def _build(self) -> StateGraph:
        g = StateGraph(PipelineState)
        g.add_node(S.ExtractingRequirements.value, _guarded(self._extracting_requirements))
        g.add_node(ASK_CLIENT, _guarded(self._ask_client))
        g.add_node(S.AwaitingEscalationAnswer.value, self._awaiting_escalation_answer)
        g.add_node(RESOLVE, _guarded(self._resolve_by_majority))
        g.add_node(S.AwaitingConfirmation.value, self._awaiting_confirmation)
        g.add_node(S.Designing.value, _guarded(self._designing))
        g.add_node(S.GeneratingCode.value, _guarded(self._generating_code, S.GeneratingCode))
        g.add_node(S.GeneratingTests.value, _guarded(self._generating_tests, S.GeneratingTests))
        g.add_node(S.SecurityScanning.value, _guarded(self._security_scanning, S.SecurityScanning))
        g.add_node(S.Testing.value, _guarded(self._testing, S.Testing))
        g.add_node(S.Repairing.value, _guarded(self._repairing, S.Repairing))
        g.add_node(S.BundleReady.value, self._finish(S.BundleReady))
        g.add_node(S.RepairEscalated.value, self._finish(S.RepairEscalated))
        g.add_node(S.Halted.value, self._halted)

        g.add_edge(START, S.ExtractingRequirements.value)
        g.add_conditional_edges(
            S.ExtractingRequirements.value, self._after_extraction, [ASK_CLIENT, RESOLVE, S.Halted.value]
        )
        g.add_conditional_edges(
            ASK_CLIENT, self._next_or_halt(S.AwaitingEscalationAnswer), [S.AwaitingEscalationAnswer.value, S.Halted.value]
        )
        g.add_edge(S.AwaitingEscalationAnswer.value, S.ExtractingRequirements.value)
        g.add_conditional_edges(
            RESOLVE, self._next_or_halt(S.AwaitingConfirmation), [S.AwaitingConfirmation.value, S.Halted.value]
        )
        g.add_edge(S.AwaitingConfirmation.value, S.Designing.value)
        for step, following in (
            (S.Designing, S.GeneratingCode),
            (S.GeneratingCode, S.GeneratingTests),
            (S.GeneratingTests, S.SecurityScanning),
            (S.Repairing, S.SecurityScanning),
        ):
            g.add_conditional_edges(step.value, self._next_or_halt(following), [following.value, S.Halted.value])
        g.add_conditional_edges(
            S.SecurityScanning.value,
            self._decided_or_halt,
            [S.Testing.value, S.Repairing.value, S.RepairEscalated.value, S.Halted.value],
        )
        g.add_conditional_edges(
            S.Testing.value,
            self._decided_or_halt,
            [S.BundleReady.value, S.Repairing.value, S.RepairEscalated.value, S.Halted.value],
        )
        g.add_edge(S.BundleReady.value, END)
        g.add_edge(S.RepairEscalated.value, END)  # the client's decision (UC-06) continues from here later
        g.add_edge(S.Halted.value, END)
        return g

    def _after_extraction(self, state: PipelineState) -> str:
        if halted := halt(state):
            return halted.stage.value
        route = self._gate(state)
        return ASK_CLIENT if route.stage is S.AwaitingEscalationAnswer else RESOLVE

    @staticmethod
    def _next_or_halt(stage: PipelineStage) -> Callable[[PipelineState], str]:
        def route(state: PipelineState) -> str:
            halted = halt(state)
            return (halted.stage if halted else stage).value

        return route

    @staticmethod
    def _decided_or_halt(state: PipelineState) -> str:
        """After a scan or a test run: the stage that the rules R3 to R9 have chosen."""
        halted = halt(state)
        return halted.stage.value if halted else state["next_stage"]

    def _gate(self, state: PipelineState):
        return escalation_gate(state, self._settings().threshold, settings.max_clarification_rounds)

    # ================================================================ nodes
    def _extracting_requirements(self, state: PipelineState) -> dict:
        pid = _pid(state)
        with SessionLocal() as db:
            project = db.get(Project, pid)
            request, app_type = project.client_request, project.app_type
            project.status = S.ExtractingRequirements.value
            db.commit()
        cfg = self._settings()
        if state["rounds"] == 0:
            msg = ExtractRequest(client_request=request, app_type=app_type, n_samples=cfg.n_samples)
            result = self._invoke(pid, self._requirements_agent(pid), msg)
            with SessionLocal() as db:
                req_svc.save_extraction(db, pid, result)
                db.commit()
            requirements = [r.model_dump() for r in result.requirements]
        else:
            requirements = self._re_extract(state, request, app_type, cfg)
        return {"stage": S.ExtractingRequirements.value, "requirements": requirements}

    def _re_extract(self, state: PipelineState, request: str, app_type: str, cfg: SettingsRow) -> list[dict]:
        """FR-RQ-04: only the requirements that were asked about in this round."""
        pid, round_no = _pid(state), state["rounds"]
        old = {r["code"]: r for r in state["requirements"]}
        affected = []
        with SessionLocal() as db:
            for esc in req_svc.list_questions(db, pid):
                q = req_svc.question_of(esc)
                if q["round"] == round_no:
                    r = old[q["code"]]
                    affected.append(
                        AffectedRequirement(
                            code=r["code"], text=r["text"], category=r["category"],
                            question=q["question"], answer=esc.answer or "",
                        )
                    )
        # The option "This is not needed." is a clear answer: no LLM call is necessary.
        dropped = [a.code for a in affected if a.answer == NOT_NEEDED_OPTION]
        affected = [a for a in affected if a.code not in dropped]
        new: dict[str, dict] = {}
        result = None
        if affected:
            msg = ReExtractRequest(
                client_request=request, app_type=app_type, n_samples=cfg.n_samples, round=round_no, affected=affected
            )
            result = self._invoke(pid, self._requirements_agent(pid), msg)
            new = {r.code: r.model_dump() for r in result.requirements}
        with SessionLocal() as db:
            req_svc.remove_codes(db, pid, dropped)
            if result:
                req_svc.save_re_extraction(db, pid, result, round_no, cfg.threshold)
            db.commit()

        merged = []
        for code, r in old.items():
            n = new.get(code, r)
            if code in dropped or (not n["needed"] and n["confidence"] >= cfg.threshold):
                continue
            if not n["needed"]:
                n = {**n, "text": r["text"]}  # still unclear: keep the old text for the next question
            merged.append(n)
        return merged

    def _ask_client(self, state: PipelineState) -> dict:
        """R1: one question per low-agreement requirement, then wait (rounds++)."""
        pid = _pid(state)
        route = self._gate(state)
        round_no = route.updates["rounds"]
        low = [ScoredRequirement(**r) for r in low_agreement(state, self._settings().threshold)]
        with SessionLocal() as db:
            request = db.get(Project, pid).client_request
        agent = self._requirements_agent(pid)
        questions = [self._invoke(pid, agent, QuestionRequest(client_request=request, requirement=r)) for r in low]
        with SessionLocal() as db:
            req_svc.save_questions(db, pid, questions, round_no)
            db.get(Project, pid).status = route.stage.value
            db.commit()
        return {"stage": route.stage.value, "rounds": round_no, "affected": [r.code for r in low]}

    def _awaiting_escalation_answer(self, state: PipelineState) -> dict:
        self._wait_while(state, S.AwaitingEscalationAnswer)
        return {"stage": S.ExtractingRequirements.value}

    def _resolve_by_majority(self, state: PipelineState) -> dict:
        """R2: majority text for what is still unclear (ASSUMED), then wait for the confirmation."""
        pid = _pid(state)
        texts = {r["code"]: resolve_by_majority(r) for r in low_agreement(state, self._settings().threshold)}
        with SessionLocal() as db:
            req_svc.mark_assumed(db, pid, texts)
            db.get(Project, pid).status = S.AwaitingConfirmation.value
            db.commit()
        return {"stage": S.AwaitingConfirmation.value, "affected": []}

    def _awaiting_confirmation(self, state: PipelineState) -> dict:
        self._wait_while(state, S.AwaitingConfirmation)
        return {"stage": S.Designing.value}

    def _designing(self, state: PipelineState) -> dict:
        """UC-05 step 1: design, check, correct at most once (FR-AR-03), then write the skeleton files."""
        pid = _pid(state)
        with SessionLocal() as db:
            app_type = db.get(Project, pid).app_type
            requirements = [
                ConfirmedRequirement(code=r.code, text=r.text, category=r.category)
                for r in req_svc.list_requirements(db, pid)
            ]
        agent, engine = ArchitectAgent(self._llm_factory(), pid), TemplateEngine()
        request = DesignRequest(app_type=app_type, requirements=requirements)
        spec = self._invoke(pid, agent, request)
        if errors := self._validate(pid, engine, spec):
            spec = self._invoke(pid, agent, request.model_copy(update={"previous": spec, "errors": errors}))
            if errors := self._validate(pid, engine, spec):
                raise AgentError(f"The design is still not valid after one correction: {'; '.join(map(str, errors[:3]))}")

        files = engine.skeleton(spec, app_type)
        engine.write(files, arch_svc.workspace_of(pid))
        with SessionLocal() as db:
            arch_svc.save_design(db, pid, spec, files)
            db.get(Project, pid).status = S.GeneratingCode.value
            db.commit()
        report = SkeletonReport(
            fixed=[f.path for f in files if not f.developer], developer=[f.path for f in files if f.developer]
        )
        self._log(pid, "TemplateEngine", "Orchestrator", report)
        return {"stage": S.GeneratingCode.value}

    def _validate(self, pid: uuid.UUID, engine: TemplateEngine, spec: SpecContent) -> list[SpecError]:
        errors = engine.validate(spec)
        self._log(pid, "TemplateEngine", "Orchestrator", ValidationReport(errors=errors))
        return errors

    # ---------------------------------------------------------------- code, tests, scan, repair
    def _build_input(self, pid: uuid.UUID) -> tuple[SpecContent, list[ConfirmedRequirement], dict[str, str], list[str]]:
        """The design, the requirements, the newest files, and the paths that the Developer Agent writes."""
        with SessionLocal() as db:
            app_type = db.get(Project, pid).app_type
            spec = arch_svc.get_spec(db, pid)
            requirements = [
                ConfirmedRequirement(code=r.code, text=r.text, category=r.category)
                for r in req_svc.list_requirements(db, pid)
            ]
            files = build_svc.latest_files(db, pid)
        paths = [f.path for f in TemplateEngine().skeleton(spec, app_type) if f.developer]
        return spec, requirements, files, paths

    @staticmethod
    def _contents(files: dict[str, str], paths: Iterable[str]) -> list[FileContent]:
        return [FileContent(path=p, content=files[p]) for p in paths]

    def _generating_code(self, state: PipelineState) -> dict:
        """UC-05 step 2: the files are stored as version 1."""
        pid = _pid(state)
        spec, requirements, files, paths = self._build_input(pid)
        message = GenerateRequest(
            spec=spec,
            requirements=requirements,
            files=self._contents(files, paths),
            context=self._contents(files, CONTEXT_FILES),
        )
        result = self._invoke(pid, DeveloperAgent(self._llm_factory(), pid), message)
        with SessionLocal() as db:
            build_svc.save_files(db, pid, result.files, cycle=0)
            db.commit()
        return {}

    def _generating_tests(self, state: PipelineState) -> dict:
        """UC-05 step 3: every test belongs to one requirement."""
        pid = _pid(state)
        spec, requirements, _, _ = self._build_input(pid)
        suite = self._invoke(pid, self._qa_agent(pid), TestsRequest(spec=spec, requirements=requirements))
        with SessionLocal() as db:
            build_svc.save_tests(db, pid, suite.tests)
            db.commit()
        return {}

    def _prepare_workspace(self, pid: uuid.UUID) -> Path:
        """The newest version of every file plus the test file, written new before every scan and run."""
        with SessionLocal() as db:
            files = build_svc.latest_files(db, pid)
            tests = build_svc.list_tests(db, pid)
        workspace = arch_svc.workspace_of(pid)
        build_svc.write_workspace(workspace, {**files, TEST_FILE: test_file(tests)})
        return workspace

    def _security_scanning(self, state: PipelineState) -> dict:
        """UC-05 step 4, rules R3 to R5: no test run without a scan before it (FR-SD-01)."""
        pid, cycle = _pid(state), state["cycle"]
        scan = SecurityScanner().scan(self._prepare_workspace(pid), cycle)
        self._log(pid, "SecurityScanner", "Orchestrator", scan)
        if cycle and not scan.blocked and state["repair_request"]["failure_class"] == FailureClass.SECURITY_BLOCK.value:
            with SessionLocal() as db:
                build_svc.close_repair(db, pid, cycle)
                db.commit()
        route = route_after_scan(state, scan.blocked, self._settings().max_repair_cycles)
        return self._apply(pid, route, scan)

    def _testing(self, state: PipelineState) -> dict:
        """UC-05 steps 5 to 7, rules R6 to R9."""
        pid, cycle = _pid(state), state["cycle"]
        with SessionLocal() as db:
            tests = build_svc.list_tests(db, pid)
            codes = [r.code for r in req_svc.list_requirements(db, pid)]
        message = RunRequest(cycle=cycle, workspace=str(self._prepare_workspace(pid)), tests=tests, requirements=codes)
        report = self._invoke(pid, self._qa_agent(pid), message)
        with SessionLocal() as db:
            build_svc.save_run(db, pid, report)
            if cycle and report.all_passed:
                build_svc.close_repair(db, pid, cycle)
            db.commit()
        route = route_after_tests(state, report.all_passed, self._settings().max_repair_cycles)
        return self._apply(pid, route, report)

    def _apply(self, pid: uuid.UUID, route: Route, problem: ScanResult | TestRunReport) -> dict:
        """Prepare the chosen next stage: a repair request (R3, R8) or the escalation record (R4, R9)."""
        changes = {"next_stage": route.stage.value, **route.updates}
        if route.stage in (S.Repairing, S.RepairEscalated):
            _, _, _, paths = self._build_input(pid)
            request = QARepairAgent.build_repair_request(problem, paths)
            if route.stage is S.Repairing:
                self._log(pid, "QARepairAgent", "Orchestrator", request)
                changes["repair_request"] = request.model_dump(mode="json")
            else:
                notice = RepairNotice(
                    failure_class=request.failure_class, cycles=problem.cycle, error_summary=request.error_summary
                )
                with SessionLocal() as db:
                    build_svc.save_escalation(db, pid, notice)
                    db.commit()
                self._log(pid, "Orchestrator", "Client", notice)
        return changes

    def _repairing(self, state: PipelineState) -> dict:
        """One repair (UC-05, 4a and 7a): new versions of the implicated files, then scan and test again."""
        pid, cycle = _pid(state), state["cycle"]
        request = RepairRequest.model_validate(state["repair_request"])
        with SessionLocal() as db:
            after_run = request.failure_class is not FailureClass.SECURITY_BLOCK
            build_svc.save_repair(db, pid, cycle, request.failure_class.value, after_run)
            db.get(Project, pid).repair_cycles_used = cycle
            tests = build_svc.list_tests(db, pid)
            db.commit()
        spec, requirements, files, paths = self._build_input(pid)
        task = RepairTask(
            request=request,
            spec=spec,
            requirements=requirements,
            files=self._contents(files, paths),
            context=self._contents(files, CONTEXT_FILES),
            failing_code="\n\n".join(t.code for t in tests if t.name in request.failing_tests),
            guidance=state["guidance"],
        )
        result = self._invoke(pid, DeveloperAgent(self._llm_factory(), pid), task)
        with SessionLocal() as db:
            build_svc.save_files(db, pid, result.files, cycle)
            db.commit()
        return {}

    @staticmethod
    def _finish(stage: PipelineStage) -> Callable[[PipelineState], dict]:
        def run(state: PipelineState) -> dict:
            with SessionLocal() as db:
                db.get(Project, _pid(state)).status = stage.value
                db.commit()
            return {"stage": stage.value}

        return run

    def _halted(self, state: PipelineState) -> dict:
        pid = _pid(state)
        self._halt_project(pid, state["stage"], state["error"] or "Unknown error")
        return {"stage": S.Halted.value}

    # ================================================================ helpers
    def _wait_while(self, state: PipelineState, stage: PipelineStage) -> None:
        """Stop here until the API has moved the project out of `stage`."""
        with SessionLocal() as db:
            waiting = db.get(Project, _pid(state)).status == stage.value
        if waiting:
            interrupt(stage.value)

    def _settings(self) -> SettingsRow:
        with SessionLocal() as db:
            return db.get(SettingsRow, 1)

    def _requirements_agent(self, pid: uuid.UUID) -> RequirementsAgent:
        return RequirementsAgent(self._llm_factory(), pid, settings.same_meaning_threshold)

    def _qa_agent(self, pid: uuid.UUID) -> QARepairAgent:
        return QARepairAgent(self._llm_factory(), pid, self._sandbox_factory(self._settings().sandbox_timeout_s))

    def _invoke(self, pid: uuid.UUID, agent, message: BaseModel):
        """Call an agent and log both messages (FR-OR-06)."""
        self._log(pid, "Orchestrator", agent.name, message)
        reply = agent.run(message)
        self._log(pid, agent.name, "Orchestrator", reply)
        return reply

    @staticmethod
    def _log(pid: uuid.UUID, sender: str, receiver: str, message: BaseModel) -> None:
        payload = {"type": type(message).__name__, **message.model_dump(mode="json")}
        with SessionLocal() as db:
            db.add(AgentMessage(project_id=pid, sender=sender, receiver=receiver, payload=payload))
            db.commit()

    def _halt_project(self, pid: uuid.UUID, stage: str, reason: str) -> None:
        logger.error("Pipeline halted: project=%s stage=%s reason=%s", pid, stage, reason)
        with SessionLocal() as db:
            db.get(Project, pid).status = S.Halted.value
            db.commit()
        self._log(pid, "Orchestrator", "Administrator", HaltNotice(stage=stage, reason=reason))

    # ================================================================ running
    def _start(self, pid: uuid.UUID) -> None:
        if self._inline:
            self.run_pipeline(pid)
        else:
            self._pool.submit(self.run_pipeline, pid)

    def run_pipeline(self, pid: uuid.UUID) -> None:
        """Start the project, or continue it from its last checkpoint, until it waits or ends."""
        config = {"configurable": {"thread_id": str(pid)}}
        with self._locks[pid]:  # one run per project at a time
            try:
                snapshot = self.graph.get_state(config)
                if not snapshot.values:
                    with SessionLocal() as db:
                        run_config = db.get(Project, pid).config
                    self.graph.invoke(initial_state(str(pid), run_config), config)
                elif snapshot.interrupts:
                    self.graph.invoke(Command(resume=True), config)
                elif snapshot.next:
                    self.graph.invoke(None, config)
                elif previous := self._continue_after(pid):
                    self.graph.update_state(config, {}, as_node=previous)
                    self.graph.invoke(None, config)
            except Exception as exc:  # e.g. the checkpoint file cannot be written
                logger.exception("Pipeline crashed in project %s", pid)
                self._halt_project(pid, "Orchestrator", f"Unexpected platform error ({type(exc).__name__}).")

    @staticmethod
    def _continue_after(pid: uuid.UUID) -> str | None:
        with SessionLocal() as db:
            return CONTINUE_AFTER.get(db.get(Project, pid).status)

    def recover(self) -> None:
        """After a server restart: continue the projects that were in the middle of a step."""
        with SessionLocal() as db:
            ids = list(db.scalars(select(Project.project_id).where(Project.status.in_(RUNNING_STAGES))))
        for pid in ids:
            self._start(pid)

    # ================================================================ called by the API
    def create_project(self, db: Session, user: User, app_type: str, client_request: str, title: str | None) -> Project:
        """UC-02 steps 2 and 3: store the project and start the pipeline."""
        project = project_svc.create_project(db, user, app_type, client_request, title)
        self._start(project.project_id)
        return project

    @staticmethod
    def _require(project: Project, stage: PipelineStage) -> None:
        if project.status != stage.value:
            raise WrongStage(f"This is not possible now: the project is in {project.status}.")

    @staticmethod
    def _move(db: Session, project: Project, old: PipelineStage, new: PipelineStage) -> bool:
        """Change the status only if nobody else did it first (e.g. a double click)."""
        done = db.execute(
            update(Project)
            .where(Project.project_id == project.project_id, Project.status == old.value)
            .values(status=new.value)
            .execution_options(synchronize_session=False)
        )
        return done.rowcount == 1

    def submit_answer(self, db: Session, project: Project, esc: Escalation, answer: str, user: User) -> int:
        """UC-03 steps 2 and 3. Returns how many questions are still open; at 0 the pipeline continues."""
        self._require(project, S.AwaitingEscalationAnswer)
        if esc.answer is not None:
            raise WrongStage("This question is already answered.")
        req_svc.answer_question(db, esc, answer, user)
        db.commit()
        still_open = sum(1 for e in req_svc.list_questions(db, project.project_id) if e.answer is None)
        if still_open == 0:
            moved = self._move(db, project, S.AwaitingEscalationAnswer, S.ExtractingRequirements)
            db.commit()
            if moved:
                self._start(project.project_id)
        return still_open

    def add_requirement(self, db: Session, project: Project, text: str, category: str) -> Requirement:
        self._require(project, S.AwaitingConfirmation)
        row = req_svc.add_requirement(db, project, text, category)
        db.commit()
        return row

    def update_requirement(
        self, db: Session, project: Project, req_id: uuid.UUID, text: str, category: str | None
    ) -> Requirement:
        self._require(project, S.AwaitingConfirmation)
        row = req_svc.edit_requirement(db, project, req_id, text, category)
        db.commit()
        return row

    def delete_requirement(self, db: Session, project: Project, req_id: uuid.UUID) -> None:
        self._require(project, S.AwaitingConfirmation)
        req_svc.delete_requirement(db, project, req_id)
        db.commit()

    def confirm_requirements(self, db: Session, project: Project, user: User) -> None:
        """UC-04 steps 3 and 4: record user and time, then the pipeline continues in Designing."""
        self._require(project, S.AwaitingConfirmation)
        if not self._move(db, project, S.AwaitingConfirmation, S.Designing):
            db.rollback()
            raise WrongStage("The requirements are already confirmed.")
        try:
            req_svc.confirm_all(db, project, user)
        except req_svc.RequirementError:
            db.rollback()
            raise
        db.commit()
        self._start(project.project_id)


# ---------------------------------------------------------------- one orchestrator per server
_instance: Orchestrator | None = None


def get_orchestrator() -> Orchestrator:
    """FastAPI dependency."""
    global _instance
    if _instance is None:
        _instance = Orchestrator()
    return _instance


def close_orchestrator() -> None:
    global _instance
    if _instance is not None:
        _instance.close()
        _instance = None
