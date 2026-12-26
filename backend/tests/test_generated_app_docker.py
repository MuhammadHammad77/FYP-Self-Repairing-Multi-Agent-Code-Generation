"""Module M5–M8 – real sandbox test of a generated module – owner: Muhammad Azeen Waqas – FR-DV-01, FR-QA-01..03, FR-SD-01

The recorded clinic code is written by the Developer Agent, scanned by Bandit and tested in a real
container: the first version has one failing test, the repaired version passes all tests.
"""
import pytest

from app.agents.developer_agent import DeveloperAgent
from app.agents.qa_repair_agent import TEST_FILE, QARepairAgent, test_file
from app.schemas.architecture import ConfirmedRequirement, SpecContent
from app.schemas.build import FileContent, GenerateRequest, RepairTask, RunRequest, TestsRequest
from app.services.build import write_workspace
from app.services.llm_client import FakeProvider, LLMClient
from app.services.security_scanner import SecurityScanner
from app.services.template_engine import TemplateEngine

pytestmark = pytest.mark.docker

FAILING = "test_doctor_cannot_have_two_appointments_at_the_same_time"
BASE = [
    "An appointment has a patient, a doctor, a date and a time.",
    "A patient can book an appointment with a doctor.",
    "The receptionist can cancel an appointment.",
    "The receptionist can reschedule an appointment to another date and time.",
    "A doctor cannot have two appointments at the same time.",
]
CANCEL_24H = "An appointment can be cancelled only until 24 hours before it starts."
CANCEL_ANY = "An appointment can be cancelled at any time, also on the same day."


@pytest.mark.parametrize(
    "rules",
    [(CANCEL_24H, "A patient can see only their own appointments."), (CANCEL_ANY, "A patient can see all appointments.")],
)
def test_first_version_fails_one_test_and_the_repair_passes(tmp_path, rules):
    pid = _project()
    llm = LLMClient(provider=FakeProvider())
    developer, qa = DeveloperAgent(llm, pid), QARepairAgent(llm, pid)
    spec = SpecContent.model_validate(FakeProvider().responses["architect.design"])
    reqs = [ConfirmedRequirement(code=f"R{i}", text=t, category="rule") for i, t in enumerate([*BASE, *rules], 1)]
    skeleton = TemplateEngine().skeleton(spec, "BOOKING")
    files = {f.path: f.content for f in skeleton}
    own = [f.path for f in skeleton if f.developer]

    def contents():
        return [FileContent(path=p, content=files[p]) for p in own]

    def check(cycle):
        write_workspace(tmp_path / "ws", {**files, TEST_FILE: test_file(suite.tests)})
        assert not SecurityScanner().scan(tmp_path / "ws", cycle).blocked
        return qa.run(
            RunRequest(cycle=cycle, workspace=str(tmp_path / "ws"), tests=suite.tests, requirements=[r.code for r in reqs])
        )

    files |= {f.path: f.content for f in developer.run(GenerateRequest(spec=spec, requirements=reqs, files=contents())).files}
    suite = qa.run(TestsRequest(spec=spec, requirements=reqs))
    assert suite.uncovered == []

    first = check(0)
    assert first.failure_class == "ASSERTION", first.trace
    assert [r.name for r in first.results if r.status != "passed"] == [FAILING]
    assert first.coverage["R5"] == "partially covered"

    request = qa.build_repair_request(first, own)
    assert request.implicated_files == ["app/routers/appointments.py"]
    files |= {f.path: f.content for f in developer.run(RepairTask(request=request, spec=spec, requirements=reqs, files=contents())).files}
    second = check(1)
    assert second.all_passed, second.trace
    assert set(second.coverage.values()) == {"covered"}


def _project():
    from app.core.db import SessionLocal
    from app.models import Project, User

    with SessionLocal() as db:
        user = User(name="A", email="a@example.com", password_hash="x")
        db.add(user)
        db.flush()
        project = Project(user_id=user.user_id, title="t", app_type="BOOKING", client_request="Clinic")
        db.add(project)
        db.commit()
        return project.project_id
