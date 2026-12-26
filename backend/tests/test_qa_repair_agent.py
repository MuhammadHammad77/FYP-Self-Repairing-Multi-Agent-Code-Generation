"""Module M7 – tests for the QA/Repair Agent – owner: Muhammad Azeen Waqas – FR-QA-01..03"""
import json

import pytest

from app.agents.base_agent import AgentError, InvalidAgentOutput
from app.agents.qa_repair_agent import TEST_COMMAND, QARepairAgent, coverage, test_file
from app.schemas.architecture import ConfirmedRequirement, SpecContent
from app.schemas.build import Finding, GeneratedTest, RunRequest, ScanResult, TestOutcome, TestsRequest
from app.schemas.sandbox import SandboxResult
from app.services.llm_client import FakeProvider
from tests.fakes import CODE_FILES, ROUTER, ScriptedProvider, qa_tests

SPEC = SpecContent.model_validate(FakeProvider().responses["architect.design"])
TESTS = [GeneratedTest(req=r, name=n, code=f"def {n}(): ...") for r, n in [("R1", "test_a"), ("R1", "test_b"), ("R2", "test_c")]]


class Sandbox:
    def __init__(self, result):
        self.result = result

    def run(self, workspace, command):
        self.called = (workspace, command)
        return self.result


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

    def make(answers=None, result=None):
        provider = ScriptedProvider(answers or {})
        made = QARepairAgent(provider.client(), pid, Sandbox(result))
        made.provider = provider
        return made

    return make


def ask(*codes):
    return TestsRequest(spec=SPEC, requirements=[ConfirmedRequirement(code=c, text=f"Rule {c}.", category="rule") for c in codes])


# ------------------------------------------------------------ FR-QA-01: tests
def test_every_requirement_gets_a_test_and_a_tag(agent):
    a = agent({"qa.tests": qa_tests(test_a="R1", test_b="R2")})
    suite = a.run(ask("R1", "R2"))
    assert suite.uncovered == [] and a.provider.keys() == ["qa.tests"]
    text = test_file(suite.tests)
    compile(text, "x", "exec")
    assert '@pytest.mark.req("R1")\ndef test_a(client):' in text and '@pytest.mark.req("R2")\ndef test_b(client):' in text


def test_missing_requirements_are_asked_once_more(agent):
    a = agent({"qa.tests": qa_tests(test_a="R1"), "qa.tests.missing": qa_tests(test_b="R2")})
    suite = a.run(ask("R1", "R2", "R3"))
    assert [t.req for t in suite.tests] == ["R1", "R2"] and suite.uncovered == ["R3"]
    assert "Rule R1." not in a.provider.calls[1][2] and "Rule R3." in a.provider.calls[1][2]


def test_no_tests_at_all_is_an_error(agent):
    with pytest.raises(AgentError, match="wrote no tests"):
        agent({"qa.tests": '{"tests": []}', "qa.tests.missing": '{"tests": []}'}).run(ask("R1"))


def one(code, name="test_a", req="R1"):
    return json.dumps({"tests": [{"req": req, "name": name, "code": code}]})


@pytest.mark.parametrize(
    "bad",
    [
        one("def test_a(client):\n    assert True", req="R9"),  # unknown requirement
        one("def test_a(client:\n    assert True"),  # syntax error
        one("def test_other(client):\n    assert True"),  # another name
        one("def test_a(client):\n    client.get('/')"),  # checks nothing
        one("import os\ndef test_a(client):\n    assert True"),  # more than the function
        one("def test_a(client):\n    import os\n    assert os.getcwd()"),  # import that is not allowed
        one("@pytest.mark.skip\ndef test_a(client):\n    assert True"),  # the tag is added by the platform
        one("def helper():\n    assert True", name="helper"),
    ],
)
def test_wrong_tests_are_rejected(agent, bad):
    good = qa_tests(test_a="R1")
    assert len(agent({"qa.tests": [bad, good]}).run(ask("R1")).tests) == 1
    with pytest.raises(InvalidAgentOutput):
        agent({"qa.tests": bad}).run(ask("R1"))


# ------------------------------------------------------------ FR-QA-02: results and coverage
def junit(**cases):
    """name=None (passed) or name=(tag, message)"""
    items = [
        f'<testcase name="{n}">' + (f'<{c[0]} message="{c[1]}"/>' if c else "") + "</testcase>" for n, c in cases.items()
    ]
    return f"<testsuites><testsuite>{''.join(items)}</testsuite></testsuites>"


def run(agent, result, cycle=0):
    a = agent(result=result)
    return a.run(RunRequest(cycle=cycle, workspace="ws", tests=TESTS, requirements=["R1", "R2", "R3"])), a


def test_coverage_has_all_four_values():
    outcomes = [
        TestOutcome(name=n, req=r, status=s)
        for n, r, s in [("a", "R1", "passed"), ("b", "R2", "passed"), ("c", "R2", "failed"), ("d", "R3", "error")]
    ]
    assert coverage(["R1", "R2", "R3", "R4"], outcomes) == {
        "R1": "covered", "R2": "partially covered", "R3": "failing", "R4": "uncovered",
    }


def test_all_passed(agent):
    report, a = run(agent, SandboxResult(exit_code=0, junit_report=junit(test_a=None, test_b=None, test_c=None), duration_s=1))
    assert report.all_passed and (report.passed, report.failed, report.failure_class) == (3, 0, None)
    assert report.coverage == {"R1": "covered", "R2": "covered", "R3": "uncovered"}
    assert a.sandbox.called[1] == TEST_COMMAND


def test_a_test_that_did_not_run_is_not_passed(agent):
    report, _ = run(agent, SandboxResult(exit_code=0, junit_report=junit(test_a=None, test_b=("skipped", "s")), duration_s=1))
    assert not report.all_passed and [r.status for r in report.results] == ["passed", "error", "error"]


# ------------------------------------------------------------ FR-QA-03: failure classes
FAILED = "AssertionError: assert 201 == 409"


@pytest.mark.parametrize(
    "result, expected, files",
    [
        (dict(exit_code=1, junit_report=junit(test_a=None, test_b=None, test_c=("failure", FAILED))), "ASSERTION", [ROUTER]),
        (dict(exit_code=1, junit_report=junit(test_a=None, test_b=("failure", "KeyError: 1"), test_c=("failure", FAILED)),
              stdout="app/schemas/appointments.py:9: KeyError"), "RUNTIME", ["app/schemas/appointments.py"]),
        (dict(exit_code=4, stderr='File "/w/app/models/appointments.py", line 3\nSyntaxError: invalid syntax'),
         "SYNTAX_IMPORT", ["app/models/appointments.py"]),
        (dict(exit_code=4, stderr="ImportError: cannot import name 'x' from 'app.db'"), "SYNTAX_IMPORT", CODE_FILES),
        (dict(exit_code=4, stderr="ModuleNotFoundError: No module named 'app.models.wrong'"), "SYNTAX_IMPORT", CODE_FILES),
        (dict(exit_code=4, stderr="ModuleNotFoundError: No module named 'pandas'"), "DEPENDENCY", CODE_FILES),
        (dict(exit_code=137, timed_out=True), "TIMEOUT", [ROUTER]),
        (dict(exit_code=139), "RUNTIME", CODE_FILES),  # crashed without any report
        (dict(exit_code=1, junit_report="<broken"), "RUNTIME", CODE_FILES),
    ],
)
def test_failure_classes_and_implicated_files(agent, result, expected, files):
    report, a = run(agent, SandboxResult(duration_s=1, **result))
    assert report.failure_class == expected and report.error_summary
    request = a.build_repair_request(report, CODE_FILES)
    assert (request.cycle, request.failure_class, request.implicated_files) == (1, expected, files)
    assert "test_c" in request.failing_tests


def test_after_a_failed_repair_all_files_may_be_changed(agent):
    result = SandboxResult(exit_code=1, junit_report=junit(test_a=None, test_b=None, test_c=("failure", FAILED)), duration_s=1)
    report, a = run(agent, result, cycle=1)
    request = a.build_repair_request(report, CODE_FILES)
    assert (request.cycle, request.implicated_files, request.failing_tests) == (2, CODE_FILES, ["test_c"])


# ------------------------------------------------------------ SECURITY_BLOCK
def finding(path, severity="HIGH"):
    return Finding(test_id="B602", severity=severity, confidence="HIGH", path=path, line=5, message="shell=True")


def test_repair_request_from_a_blocking_scan(agent):
    scan = ScanResult(cycle=1, blocked=True, findings=[finding(ROUTER), finding("app/db.py", "LOW")])
    request = agent().build_repair_request(scan, CODE_FILES)
    assert (request.cycle, request.failure_class, request.implicated_files) == (2, "SECURITY_BLOCK", [ROUTER])
    assert request.error_summary == f"{ROUTER}, line 5: B602 shell=True"
    with pytest.raises(AgentError, match="cannot change"):
        agent().build_repair_request(ScanResult(cycle=0, blocked=True, findings=[finding("app/db.py")]), CODE_FILES)


def test_unknown_message_is_rejected(agent):
    with pytest.raises(TypeError):
        agent().run(TESTS[0])
