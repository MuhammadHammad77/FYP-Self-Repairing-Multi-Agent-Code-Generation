"""Module M1 – orchestrator tests: graph, checkpoints, waits, Halted – owner: Muhammad Hammad – FR-OR-01..07, UC-02..04"""
import json
import threading
import time

import pytest
from langgraph.graph import END
from sqlalchemy import text

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import AgentMessage, Interpretation, Project, User
from app.models import Settings as SettingsRow
from app.orchestrator.graph import Orchestrator, WrongStage
from app.schemas.messages import NOT_NEEDED_OPTION
from app.services import requirements as req_svc
from app.services.llm_client import FakeProvider
from tests.fakes import FakeSandbox, ScriptedProvider, again, code, qa_tests, reqs

BOOK = "A patient can book an appointment."
LATE = "Cancelling is allowed until one day before."
ANY = "Cancelling is allowed on the same day."
QUESTION = '{"question": "Until when can it be cancelled?"}'

DESIGN = json.dumps(FakeProvider().responses["architect.design"])

AGREE = {
    "requirements.reference": reqs(BOOK),
    "requirements.sample": reqs(BOOK),
    "architect.design": DESIGN,
    "developer.generate": code(),
    "qa.tests": qa_tests(test_book="R1"),
}
DISAGREE = {
    "requirements.reference": reqs(BOOK, LATE),
    "requirements.sample": reqs(BOOK, ANY),
    "requirements.sample.1": reqs(BOOK, LATE),
    "requirements.question": QUESTION,
}


class Flow:
    """One user, one project and one orchestrator with a scripted LLM."""

    def __init__(self, tmp_path, answers, config="FULL", inline=True, sandbox=None):
        self.provider = ScriptedProvider(answers)
        self.sandbox = sandbox or FakeSandbox()
        self.path = str(tmp_path / "cp.db")
        self.inline = inline
        self.orch = self.new_orchestrator()
        self.db = SessionLocal()
        self.user = User(name="A", email="a@example.com", password_hash="x")
        self.db.add(self.user)
        self.db.flush()
        self.project = Project(
            user_id=self.user.user_id, title="t", app_type="BOOKING", client_request="Clinic", config=config
        )
        self.db.add(self.project)
        self.db.commit()
        self.pid = self.project.project_id

    def new_orchestrator(self):
        return Orchestrator(
            self.path, llm_factory=self.provider.client, inline=self.inline, sandbox_factory=self.sandbox.factory
        )

    def restart(self):
        """The server stops and starts again: a new orchestrator with the same checkpoint file."""
        self.orch.close()
        self.orch = self.new_orchestrator()

    def run(self):
        self.orch.run_pipeline(self.pid)
        return self

    def fresh(self):
        self.db.expire_all()
        return self.db.get(Project, self.pid)

    @property
    def status(self):
        return self.fresh().status

    def requirements(self):
        self.db.expire_all()
        return {r.code: r for r in req_svc.list_requirements(self.db, self.pid)}

    def open_questions(self):
        self.db.expire_all()
        return [q for q in req_svc.list_questions(self.db, self.pid) if q.answer is None]

    def answer_all(self, answer):
        for q in self.open_questions():
            self.orch.submit_answer(self.db, self.fresh(), q, answer, self.user)

    def confirm_with_an_older_version(self, monkeypatch, step):
        """An older version of the program had no code for this step: its graph ended here."""

        def stopped(orchestrator, state):
            raise KeyboardInterrupt

        with monkeypatch.context() as m:
            m.setattr(Orchestrator, step, stopped)
            self.restart()
            with pytest.raises(KeyboardInterrupt):
                self.orch.confirm_requirements(self.db, self.fresh(), self.user)
        config = {"configurable": {"thread_id": str(self.pid)}}
        self.orch.graph.update_state(config, None, as_node=END)
        assert self.orch.graph.get_state(config).next == ()
        self.restart()

    def close(self):
        self.orch.close()
        self.db.close()


@pytest.fixture
def flow(tmp_path):
    flows = []

    def make(answers, **kw):
        flows.append(Flow(tmp_path, answers, **kw))
        return flows[-1]

    yield make
    for f in flows:
        f.close()


def test_full_agreement_goes_straight_to_confirmation(flow):
    f = flow(AGREE).run()
    assert f.status == "AwaitingConfirmation"
    assert f.requirements()["R1"].confidence == 1.0 and f.requirements()["R1"].status == "EXTRACTED"
    assert f.open_questions() == []


def test_low_confidence_asks_and_the_answer_changes_only_that_requirement(flow):
    f = flow({**DISAGREE, "requirements.reextract.reference": again(R2=ANY), "requirements.reextract.sample": again(R2=ANY)})
    f.run()
    assert f.status == "AwaitingEscalationAnswer"
    assert f.requirements()["R2"].status == "ESCALATED" and f.requirements()["R2"].confidence == 0.2
    [q] = f.open_questions()
    assert req_svc.question_of(q) == {
        "round": 1, "code": "R2", "question": "Until when can it be cancelled?", "options": [ANY, LATE],
    }
    f.answer_all(ANY)
    assert f.status == "AwaitingConfirmation"
    r = f.requirements()
    assert (r["R2"].text, r["R2"].confidence, r["R2"].status) == (ANY, 1.0, "EXTRACTED")
    assert r["R1"].text == BOOK
    [q] = req_svc.list_questions(f.db, f.pid)
    assert q.answer == ANY and q.answered_by == f.user.user_id and q.answered_at is not None
    assert f.db.query(Interpretation).filter_by(project_id=f.pid).count() == 10  # 5 in round 0 and 5 in round 1


def test_after_two_rounds_the_majority_is_assumed(flow):
    f = flow(
        {**DISAGREE, "requirements.reextract.reference": again(R2=LATE), "requirements.reextract.sample": again(R2=ANY)}
    ).run()
    f.answer_all("I do not know")
    assert f.status == "AwaitingEscalationAnswer" and len(req_svc.list_questions(f.db, f.pid)) == 2
    f.answer_all("I still do not know")
    assert f.status == "AwaitingConfirmation"
    r2 = f.requirements()["R2"]
    assert (r2.text, r2.status, r2.confidence) == (ANY, "ASSUMED", 0.0)
    assert len(req_svc.list_questions(f.db, f.pid)) == 2  # never a third round


def test_no_escalation_configuration_uses_the_majority(flow):
    f = flow(DISAGREE, config="NO_ESCALATION").run()
    assert f.status == "AwaitingConfirmation" and f.open_questions() == []
    assert (f.requirements()["R2"].text, f.requirements()["R2"].status) == (ANY, "ASSUMED")


def test_not_needed_option_removes_the_requirement_without_llm_calls(flow):
    f = flow(DISAGREE).run()
    calls = len(f.provider.calls)
    f.answer_all(NOT_NEEDED_OPTION)
    assert f.status == "AwaitingConfirmation" and list(f.requirements()) == ["R1"]
    assert len(f.provider.calls) == calls
    [q] = req_svc.list_questions(f.db, f.pid)
    assert q.req_id is None and req_svc.question_of(q)["code"] == "R2"  # the question is kept


def test_free_text_can_remove_a_requirement(flow):
    f = flow(
        {**DISAGREE, "requirements.reextract.reference": again(R2=None), "requirements.reextract.sample": again(R2=None)}
    ).run()
    f.answer_all("we do not cancel")
    assert f.status == "AwaitingConfirmation" and list(f.requirements()) == ["R1"]


def test_threshold_and_number_of_samples_come_from_the_settings_table(flow):
    f = flow(DISAGREE)
    row = f.db.get(SettingsRow, 1)
    row.threshold, row.n_samples = 0.1, 4
    f.db.commit()
    f.run()
    assert f.status == "AwaitingConfirmation"  # confidence 0.25 is not below 0.1
    assert f.requirements()["R2"].confidence == 0.25


def test_every_message_is_logged(flow):
    f = flow(DISAGREE).run()
    rows = f.db.query(AgentMessage).order_by(text("rowid")).all()
    assert [(m.sender, m.payload["type"]) for m in rows] == [
        ("Orchestrator", "ExtractRequest"),
        ("RequirementsAgent", "ExtractionResult"),
        ("Orchestrator", "QuestionRequest"),
        ("RequirementsAgent", "ClarificationQuestion"),
    ]


# ------------------------------------------------------------ Halted (R13)
def _halt_reason(f):
    msg = f.db.query(AgentMessage).filter_by(receiver="Administrator").one()
    return msg.payload["reason"]


@pytest.mark.parametrize(
    "answers, reason",
    [
        ({**AGREE, "requirements.reference": RuntimeError("429 secret-detail")}, "not available after 3 retries"),
        ({**AGREE, "requirements.reference": "bad"}, "invalid answer twice"),
        ({**AGREE, "requirements.sample": "bad"}, "Only 0 of 5"),
        ({**DISAGREE, "requirements.question": "bad"}, "invalid answer twice"),
    ],
)
def test_platform_errors_halt_the_pipeline(flow, answers, reason):
    f = flow(answers).run()
    assert f.status == "Halted"
    assert reason in _halt_reason(f) and "secret-detail" not in _halt_reason(f)


def test_token_budget_halts(flow):
    f = flow(AGREE)
    f.project.tokens_used = 300_000
    f.db.commit()
    assert f.run().status == "Halted" and "Token budget" in _halt_reason(f)
    assert f.provider.calls == []


def test_missing_api_key_halts_with_a_clear_message(flow, monkeypatch):
    from app.services.llm_client import LLMClient

    f = flow(AGREE)
    monkeypatch.setattr(settings, "llm_mode", "real")
    monkeypatch.setattr(settings, "google_api_key", None)
    f.orch._llm_factory = LLMClient
    assert f.run().status == "Halted" and "GOOGLE_API_KEY" in _halt_reason(f)


def test_unexpected_error_halts_without_details(flow, monkeypatch):
    f = flow(AGREE)
    monkeypatch.setattr(req_svc, "save_extraction", lambda *a: 1 / 0)
    assert f.run().status == "Halted"
    assert _halt_reason(f) == "Unexpected platform error (ZeroDivisionError)."


# ------------------------------------------------------------ checkpoints and restart
def test_waiting_project_continues_after_a_restart(flow):
    f = flow({**DISAGREE, "requirements.reextract.reference": again(R2=ANY), "requirements.reextract.sample": again(R2=ANY)})
    f.run()
    f.restart()
    f.orch.recover()  # nothing to do: the project waits for the client
    assert f.status == "AwaitingEscalationAnswer"
    before = f.provider.keys().count("requirements.reference")
    f.answer_all(ANY)
    assert f.status == "AwaitingConfirmation"
    assert f.provider.keys().count("requirements.reference") == before  # the first extraction is not repeated


def test_crash_after_the_last_answer_is_recovered(flow):
    """The answer is saved and the status is changed, but the server stops before the pipeline continues."""
    f = flow({**DISAGREE, "requirements.reextract.reference": again(R2=ANY), "requirements.reextract.sample": again(R2=ANY)})
    f.run()
    f.orch._start = lambda pid: None
    f.answer_all(ANY)
    assert f.status == "ExtractingRequirements"
    f.restart()
    f.orch.recover()
    assert f.status == "AwaitingConfirmation" and f.requirements()["R2"].text == ANY


def test_crash_in_the_middle_of_a_step_repeats_only_that_step(flow):
    class ServerStopped(BaseException):
        """Not an Exception, so the step cannot handle it: like a killed process."""

    f = flow({**DISAGREE, "requirements.question": [ServerStopped(), QUESTION]})
    with pytest.raises(ServerStopped):
        f.run()
    assert f.status == "ExtractingRequirements"
    f.restart()
    f.orch.recover()
    assert f.status == "AwaitingEscalationAnswer"
    assert f.provider.keys().count("requirements.reference") == 1  # taken from the checkpoint
    assert len(f.open_questions()) == 1


# ------------------------------------------------------------ confirmation
def test_confirm_records_user_and_time_and_the_build_starts(flow):
    f = flow(AGREE).run()
    f.orch.confirm_requirements(f.db, f.fresh(), f.user)
    assert f.status == "BundleReady"  # the build is finished
    r = f.requirements()["R1"]
    assert r.status == "CONFIRMED" and r.confirmed_by == f.user.user_id and r.confirmed_at is not None
    with pytest.raises(WrongStage):
        f.orch.confirm_requirements(f.db, f.fresh(), f.user)


def test_double_confirm_with_an_old_page_is_rejected(flow):
    f = flow(AGREE).run()
    with SessionLocal() as other:
        old_copy = other.get(Project, f.pid)
        f.orch.confirm_requirements(f.db, f.fresh(), f.user)
        with pytest.raises(WrongStage, match="already confirmed"):
            f.orch.confirm_requirements(other, old_copy, f.user)


def test_empty_list_cannot_be_confirmed(flow):
    f = flow(AGREE).run()
    f.orch.delete_requirement(f.db, f.fresh(), f.requirements()["R1"].req_id)
    with pytest.raises(req_svc.RequirementError, match="At least one"):
        f.orch.confirm_requirements(f.db, f.fresh(), f.user)
    assert f.status == "AwaitingConfirmation"


# ------------------------------------------------------------ background threads
def test_pipelines_run_in_the_background_three_at_a_time(tmp_path):
    lock, active, peak = threading.Lock(), [0], [0]

    class SlowProvider(ScriptedProvider):
        def complete(self, prompt, *, key, temperature):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.02)
            with lock:
                active[0] -= 1
            return super().complete(prompt, key=key, temperature=temperature)

    f = Flow(tmp_path, AGREE, inline=False)
    f.provider = SlowProvider(AGREE)
    f.orch._llm_factory = f.provider.client
    try:
        started = time.monotonic()
        ids = [f.orch.create_project(f.db, f.user, "BOOKING", "Clinic", None).project_id for _ in range(5)]
        assert time.monotonic() - started < 1  # the request does not wait for the pipeline
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            f.db.expire_all()
            states = {f.db.get(Project, i).status for i in ids}
            if states == {"AwaitingConfirmation"}:
                break
            time.sleep(0.05)
        assert states == {"AwaitingConfirmation"}
        assert 1 < peak[0] <= 3
    finally:
        f.close()
