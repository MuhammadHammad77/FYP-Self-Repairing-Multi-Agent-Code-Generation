"""Module M2 – Requirements Agent tests – owner: Muhammad Hammad – FR-RQ-01..04, FR-OR-02"""
import json
import pytest

from app.agents.base_agent import InvalidAgentOutput, extract_json
from app.agents.requirements_agent import INDEPENDENT, MOST_LIKELY, RequirementsAgent, TooFewInterpretations
from app.core.db import SessionLocal
from app.models import Project, User
from app.schemas.messages import (
    NOT_NEEDED_OPTION,
    AffectedRequirement,
    ExtractRequest,
    QuestionRequest,
    ReExtractRequest,
    ScoredRequirement,
    Variant,
)
from tests.fakes import ScriptedProvider, again, reqs

TEXT = "A patient can book an appointment."
MSG = ExtractRequest(client_request="A clinic", app_type="BOOKING", n_samples=5)


@pytest.fixture
def agent():
    with SessionLocal() as db:
        user = User(name="A", email="a@example.com", password_hash="x")
        db.add(user)
        db.flush()
        p = Project(user_id=user.user_id, title="t", app_type="BOOKING", client_request="A clinic")
        db.add(p)
        db.commit()
        pid = p.project_id

    def make(answers):
        provider = ScriptedProvider(answers)
        a = RequirementsAgent(provider.client(), pid, 0.8)
        a.provider = provider
        return a

    return make


def test_one_reference_and_five_interpretations(agent):
    a = agent({"requirements.reference": reqs(TEXT), "requirements.sample": reqs(TEXT)})
    result = a.run(MSG)
    assert [(k, t) for k, t, _ in a.provider.calls] == [("requirements.reference", 0.0)] + [
        (f"requirements.sample.{i}", 0.8) for i in range(1, 6)
    ]
    assert [(r.code, r.text, r.confidence) for r in result.requirements] == [("R1", TEXT, 1.0)]
    assert [i.sample_no for i in result.interpretations] == [1, 2, 3, 4, 5]


def test_interpretations_are_asked_to_be_independent(agent):
    """The same guess in all interpretations would give 100% confidence and no question."""
    a = agent({"requirements.reference": reqs(TEXT), "requirements.sample": reqs(TEXT)})
    a.run(MSG)
    prompts = {key: prompt for key, _, prompt in a.provider.calls}
    assert MOST_LIKELY in prompts["requirements.reference"] and INDEPENDENT not in prompts["requirements.reference"]
    assert all(INDEPENDENT in prompts[f"requirements.sample.{i}"] for i in range(1, 6))


def test_invalid_answer_is_sent_back_once_with_the_error(agent):
    a = agent({"requirements.reference": ["no json", reqs(TEXT)], "requirements.sample": reqs(TEXT)})
    assert a.run(MSG).requirements[0].text == TEXT
    retry_prompt = a.provider.calls[1][2]
    assert "Your previous answer was invalid" in retry_prompt


def test_reference_invalid_twice_is_an_error(agent):
    a = agent({"requirements.reference": '{"requirements": []}', "requirements.sample": reqs(TEXT)})
    with pytest.raises(InvalidAgentOutput, match="invalid answer twice"):
        a.run(MSG)
    assert len(a.provider.calls) == 2


def test_invalid_interpretation_is_resampled_once_then_discarded(agent):
    a = agent(
        {
            "requirements.reference": reqs(TEXT),
            "requirements.sample": reqs(TEXT),
            "requirements.sample.2": "bad",
            "requirements.sample.4": ["bad", reqs(TEXT)],
        }
    )
    result = a.run(MSG)
    assert result.discarded == 1 and [i.sample_no for i in result.interpretations] == [1, 3, 4, 5]
    assert a.provider.keys().count("requirements.sample.2") == 2
    assert result.requirements[0].confidence == 1.0  # 4 of 4 valid interpretations


def test_fewer_than_three_valid_interpretations(agent):
    bad = {f"requirements.sample.{i}": "bad" for i in (1, 2, 3)}
    with pytest.raises(TooFewInterpretations, match="Only 2 of 5"):
        agent({"requirements.reference": reqs(TEXT), "requirements.sample": reqs(TEXT), **bad}).run(MSG)


def test_json_inside_markdown_is_accepted():
    assert extract_json('Here it is:\n```json\n{"a": {"b": 1}}\n```') == '{"a": {"b": 1}}'


def _affected(code, answer="At any time."):
    return AffectedRequirement(code=code, text="Old text.", category="rule", question="When?", answer=answer)


def test_re_extract_returns_only_the_affected_codes(agent):
    a = agent(
        {
            "requirements.reextract.reference": again(R2="New text for two.", R9="Extra."),
            "requirements.reextract.sample": again(R2="New text for two."),
        }
    )
    msg = ReExtractRequest(
        client_request="A clinic", app_type="BOOKING", n_samples=5, round=1, affected=[_affected("R2", "Any\n time")]
    )
    result = a.run(msg)
    assert [(r.code, r.text, r.confidence) for r in result.requirements] == [("R2", "New text for two.", 1.0)]
    assert result.interpretations[0].round == 1
    assert "Answer for R2: Any time" in a.provider.calls[0][2]


def test_re_extract_with_a_missing_code_is_invalid(agent):
    a = agent({"requirements.reextract.reference": again(R1="Some text."), "requirements.reextract.sample": "x"})
    msg = ReExtractRequest(
        client_request="c", app_type="BOOKING", n_samples=5, round=1, affected=[_affected("R1"), _affected("R2")]
    )
    with pytest.raises(InvalidAgentOutput, match="missing requirement codes: R2"):
        a.run(msg)


@pytest.mark.parametrize(
    "variants, omitted, expected",
    [
        (["A one", "B two"], 0, ["A one", "B two"]),
        (["A one", "B two"], 1, ["A one", "B two", NOT_NEEDED_OPTION]),
        (["A one"], 0, ["A one", NOT_NEEDED_OPTION]),
        (["1", "2", "3", "4", "5"], 0, ["1", "2", "3", "4"]),
    ],
)
def test_question_options_come_from_the_variants(agent, variants, omitted, expected):
    req = ScoredRequirement(
        code="R3", text="A one", category="rule", confidence=0.2, omitted=omitted,
        variants=[Variant(text=v, votes=1) for v in variants],
    )
    a = agent({"requirements.question": '{"question": "Which one do you want?"}'})
    q = a.run(QuestionRequest(client_request="c", requirement=req))
    assert (q.code, q.question, q.options) == ("R3", "Which one do you want?", expected)


def test_unknown_message_is_rejected(agent):
    with pytest.raises(TypeError):
        agent({}).run(Variant(text="x", votes=1))


def test_recordings_can_depend_on_the_prompt():
    """A part with _if is used only when its requirement is in the prompt; {{find:...}} copies a value from it."""
    from app.services.llm_client import FakeProvider

    p = FakeProvider()
    p.responses["k"] = {
        "tests": [
            {"_if": r"^R\d+: until \d+ hours", "hours": r"{{find:^R\d+: until (\d+) hours}}"},
            {"_if": "^not there", "x": "y"},
        ],
        "code": {"_lines": ["a", {"_if": "^R6", "_lines": ["b"]}, {"_if": "^R9", "_lines": ["c"]}, "d"]},
    }
    text, _ = p.complete("List\nR6: until 24 hours before\n", key="k", temperature=0)
    assert json.loads(text) == {"tests": [{"hours": "24"}], "code": "a\nb\nd"}


def test_fake_answer_placeholder():
    from app.services.llm_client import FakeProvider

    p = FakeProvider()
    p.responses["k"] = '{"t": "{{answer:R6}}", "u": "{{answer:R7}}"}'
    text, _ = p.complete('x\nAnswer for R6: say "yes" \\ now\n', key="k", temperature=0)
    import json

    assert json.loads(text) == {"t": 'say "yes" \\ now', "u": "not asked"}
