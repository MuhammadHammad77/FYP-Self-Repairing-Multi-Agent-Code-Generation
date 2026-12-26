"""Module M5 – tests for the Developer Agent – owner: Muhammad Azeen Waqas – FR-DV-01, FR-DV-02"""
import pytest

from app.agents.base_agent import InvalidAgentOutput
from app.agents.developer_agent import DeveloperAgent
from app.schemas.architecture import ConfirmedRequirement, SpecContent
from app.schemas.build import FileContent, GenerateRequest, RepairRequest, RepairTask, TestsRequest
from app.services.llm_client import FakeProvider
from tests.fakes import CODE_FILES, ROUTER, ScriptedProvider, code

SPEC = SpecContent.model_validate(FakeProvider().responses["architect.design"])
REQS = [ConfirmedRequirement(code="R1", text="A patient\ncan book.", category="action")]
FILES = [FileContent(path=p, content=f"# skeleton of {p}") for p in CODE_FILES]


@pytest.fixture
def agent():
    from app.core.db import SessionLocal
    from app.models import Project, User

    with SessionLocal() as db:
        user = User(name="A", email="a@example.com", password_hash="x")
        db.add(user)
        db.flush()
        project = Project(user_id=user.user_id, title="t", app_type="BOOKING", client_request="Clinic")
        db.add(project)
        db.commit()
        pid = project.project_id

    def make(answers):
        provider = ScriptedProvider(answers)
        made = DeveloperAgent(provider.client(), pid)
        made.provider = provider
        return made

    return make


def generate():
    return GenerateRequest(spec=SPEC, requirements=REQS, files=FILES, context=[FileContent(path="app/db.py", content="DB CODE")])


def repair(cycle=1, guidance=None):
    request = RepairRequest(
        cycle=cycle, failure_class="ASSERTION", error_summary="assert 201 == 409", failing_tests=["test_x"],
        implicated_files=[ROUTER],
    )
    return RepairTask(request=request, spec=SPEC, requirements=REQS, files=FILES, failing_code="def test_x(): ...", guidance=guidance)


def test_generate_returns_all_files_and_the_prompt_has_everything(agent):
    a = agent({"developer.generate": code()})
    assert [f.path for f in a.run(generate()).files] == CODE_FILES
    [(key, _, prompt)] = a.provider.calls
    for part in ("R1 (action): A patient can book.", "DB CODE", f"# skeleton of {ROUTER}", '"appointments"', "409"):
        assert part in prompt
    assert key == "developer.generate" and "page_list" not in prompt


@pytest.mark.parametrize(
    "bad",
    [
        code(paths=CODE_FILES[:2]),  # one file is missing
        code(paths=[*CODE_FILES, "app/db.py"]),  # a fixed file
        code(paths=[*CODE_FILES, "../evil.py"]),
        code(paths=[*CODE_FILES, ROUTER]),  # twice
        code(text="  "),  # empty
        "no json",
    ],
)
def test_wrong_files_are_asked_again_once(agent, bad):
    assert len(agent({"developer.generate": [bad, code()]}).run(generate()).files) == 3
    with pytest.raises(InvalidAgentOutput):
        agent({"developer.generate": bad}).run(generate())


def test_repair_changes_only_implicated_files(agent):
    a = agent({"developer.repair.2": code("fixed = 1\n", [ROUTER])})
    result = a.run(repair(cycle=2, guidance="Use  the\ndoctor name"))
    assert [(f.path, f.content) for f in result.files] == [(ROUTER, "fixed = 1\n")]
    prompt = a.provider.calls[0][2]
    for part in ("Failure class: ASSERTION", "assert 201 == 409", "def test_x()", "Use the doctor name"):
        assert part in prompt
    with pytest.raises(InvalidAgentOutput, match="must not be changed|invalid"):
        agent({"developer.repair.1": code(paths=CODE_FILES)}).run(repair())


def test_recorded_answers_are_valid_python(agent):
    prompt_reqs = [
        ConfirmedRequirement(code="R5", text="A doctor cannot have two appointments at the same time.", category="rule"),
        ConfirmedRequirement(code="R6", text="An appointment can be cancelled only until 24 hours before it starts.", category="rule"),
    ]
    a = agent({})
    a.llm = type(a.llm)(provider=FakeProvider())
    first = {f.path: f.content for f in a.run(generate().model_copy(update={"requirements": prompt_reqs})).files}
    fixed = {f.path: f.content for f in a.run(repair().model_copy(update={"requirements": prompt_reqs})).files}
    for text in [*first.values(), *fixed.values()]:
        compile(text, "x", "exec")
    assert "hours=24" in first[ROUTER] and "_check_free" not in first[ROUTER] and "_check_free" in fixed[ROUTER]


def test_unknown_message_is_rejected(agent):
    with pytest.raises(TypeError):
        agent({}).run(TestsRequest(spec=SPEC, requirements=REQS))
