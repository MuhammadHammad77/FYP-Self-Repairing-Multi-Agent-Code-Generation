"""Shared base – test helpers – owner: Muhammad Hammad

ScriptedProvider plays the LLM: a test gives the answer for every call key, so all situations
(disagreement, invalid JSON, provider down) can be tested without internet.
"""
import json
import re

from app.schemas.sandbox import SandboxResult
from app.services.llm_client import LLMClient, hashed_embedding


def reqs(*texts, category="rule"):
    return json.dumps({"requirements": [{"text": t, "category": category} for t in texts]})


def again(**texts):
    """Re-extraction answer: again(R1="new text", R2=None) – None means not needed."""
    items = [
        {"code": c, "needed": t is not None, "text": t or "old text", "category": "rule"} for c, t in texts.items()
    ]
    return json.dumps({"requirements": items})


class ScriptedProvider:
    """answers: key -> text, or a list of texts (one per call; the last one is repeated), or an Exception."""

    name = "scripted"

    def __init__(self, answers):
        self.answers = {k: list(v) if isinstance(v, list) else [v] for k, v in answers.items()}
        self.calls = []  # (key, temperature, prompt)

    def complete(self, prompt, *, key, temperature):
        self.calls.append((key, temperature, prompt))
        queue = self.answers.get(key) or self.answers[key.rsplit(".", 1)[0]]
        value = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(value, BaseException):
            raise value
        return value, 10

    def embed(self, texts):
        return [hashed_embedding(t) for t in texts]

    def client(self):
        return LLMClient(provider=self, sleep=lambda _: None)

    def keys(self):
        return [c[0] for c in self.calls]


# ---------------------------------------------------------------- code generation and sandbox
CODE_FILES = [f"app/{kind}/appointments.py" for kind in ("models", "routers", "schemas")]
ROUTER = "app/routers/appointments.py"


def code(text="x = 1\n", paths=CODE_FILES):
    """Answer of the Developer Agent."""
    return json.dumps({"files": [{"path": p, "content": text} for p in paths]})


def qa_tests(**names):
    """Answer of the QA/Repair Agent: qa_tests(test_book="R1")"""
    items = [
        {"req": req, "name": name, "code": f"def {name}(client):\n    assert client is not None"} for name, req in names.items()
    ]
    return json.dumps({"tests": items})


class FakeSandbox:
    """Plays the Docker sandbox: `failing` has one entry per run (the last one is repeated).

    An entry is a set with the names of the failing tests, or an Exception.
    """

    def __init__(self, *failing):
        self.failing = list(failing) or [set()]
        self.workspaces = []  # content of the router at every run
        self.timeout_s = None

    def factory(self, timeout_s=None):
        self.timeout_s = timeout_s
        return self

    def run(self, workspace, command):
        self.workspaces.append((workspace / ROUTER).read_text(encoding="utf-8"))
        failing = self.failing.pop(0) if len(self.failing) > 1 else self.failing[0]
        if isinstance(failing, BaseException):
            raise failing
        names = re.findall(r"^def (test_\w+)", (workspace / "tests/test_requirements.py").read_text(encoding="utf-8"), re.M)
        cases = [
            f'<testcase name="{n}">'
            + ('<failure message="AssertionError: assert 201 == 409"/>' if n in failing else "")
            + "</testcase>"
            for n in names
        ]
        junit = f"<testsuites><testsuite>{''.join(cases)}</testsuite></testsuites>"
        return SandboxResult(exit_code=1 if failing else 0, junit_report=junit, duration_s=0.1)
