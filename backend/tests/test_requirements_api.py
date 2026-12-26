"""Module M4 – API tests for questions, requirements and progress – owner: Muhammad Hammad – UC-02..04, FR-UI-02..04

They use the recorded clinic example of fake mode (app/fake_llm/requirements.json).
"""
import uuid

import pytest

from app.orchestrator import graph
from tests.conftest import register_and_login
from tests.fakes import FakeSandbox

REQUEST = "A small clinic wants patients to book appointments with a doctor; the receptionist can cancel or reschedule."


@pytest.fixture
def api(client, monkeypatch):
    """A project of client A that waits for answers; `call` sends requests as client A."""
    monkeypatch.setattr(graph, "SandboxRunner", FakeSandbox().factory)  # no Docker in these tests
    headers = register_and_login(client)
    p = client.post("/api/projects", json={"client_request": REQUEST}, headers=headers).json()
    base = f"/api/projects/{p['project_id']}"

    def call(method, path, body=None, h=headers):
        return client.request(method, base + path, json=body, headers=h)

    call.client = client
    return call


def answer_all(api, choose=lambda q: q["options"][0]):
    for q in api("GET", "/escalations").json():
        if q["answer"] is None:
            r = api("POST", f"/escalations/{q['escalation_id']}/answer", {"answer": choose(q)})
            assert r.status_code == 200, r.text
    return r.json()


def test_interpretations_show_why_requirements_matched(api):
    data = api("GET", "/interpretations").json()
    assert data["threshold"] == 0.6 and data["similarity_threshold"] == 0.8
    assert [i["sample_no"] for i in data["interpretations"]] == [1, 2, 3, 4, 5]
    r6 = [s for i in data["interpretations"] for s in i["scores"] if s["code"] == "R6"]
    assert [s["match"] for s in r6] == [False, False, False, True, False]  # 1 of 5 = 0.2
    conf = {r["code"]: r["confidence"] for r in api("GET", "/requirements").json()}
    assert conf["R6"] == 0.2 and conf["R7"] == 0.4 and conf["R1"] == 1.0


def test_questions_have_options_and_only_low_confidence_is_asked(api):
    qs = api("GET", "/escalations").json()
    assert [q["code"] for q in qs] == ["R6", "R7"]
    assert all(len(q["options"]) >= 2 and q["round"] == 1 and q["answer"] is None for q in qs)
    assert qs[1]["options"] == ["A patient can see all appointments.", "A patient can see only their own appointments."]


def test_answers_with_option_and_free_text(api):
    result = answer_all(api, lambda q: q["options"][1] if q["code"] == "R7" else "Cancel until 2 hours before.")
    assert result == {"open_questions": 0}
    assert api("GET", "/progress").json()["status"] == "AwaitingConfirmation"
    texts = {r["code"]: r["text"] for r in api("GET", "/requirements").json()}
    assert texts["R6"] == "Cancel until 2 hours before."
    assert texts["R7"] == "A patient can see only their own appointments."


def test_answer_errors(api):
    q = api("GET", "/escalations").json()[0]
    path = f"/escalations/{q['escalation_id']}/answer"
    assert api("POST", path, {"answer": "   "}).status_code == 422
    assert api("POST", f"/escalations/{uuid.uuid4()}/answer", {"answer": "x"}).status_code == 404
    assert api("POST", path, {"answer": "Same day."}).json() == {"open_questions": 1}
    r = api("POST", path, {"answer": "Other"})
    assert r.status_code == 409 and "already answered" in r.json()["detail"]


def test_requirements_cannot_change_before_the_questions_are_answered(api):
    r = api("POST", "/requirements", {"text": "New one"})
    assert r.status_code == 409 and "AwaitingEscalationAnswer" in r.json()["detail"]
    assert api("POST", "/requirements/confirm").status_code == 409


def test_add_edit_delete_confirm(api):
    answer_all(api)
    r = api("POST", "/requirements", {"text": "  The admin can add doctors. ", "category": "Action"})
    assert r.status_code == 201
    new = r.json()
    assert (new["code"], new["text"], new["category"], new["confidence"]) == ("R8", "The admin can add doctors.", "action", 1.0)
    rows = api("GET", "/requirements").json()
    r5 = next(x for x in rows if x["code"] == "R5")
    edited = api("PUT", f"/requirements/{r5['req_id']}", {"text": "Two appointments cannot overlap."}).json()
    assert (edited["text"], edited["confidence"], edited["category"]) == ("Two appointments cannot overlap.", 1.0, "rule")
    for code in ("R7", "R8"):  # R7 has a question, R8 was added by hand
        rid = next(x["req_id"] for x in api("GET", "/requirements").json() if x["code"] == code)
        assert api("DELETE", f"/requirements/{rid}").status_code == 204
    assert len(api("GET", "/escalations").json()) == 2  # deleting keeps the question history
    assert api("POST", "/requirements", {"text": "ab"}).status_code == 422
    assert api("PUT", f"/requirements/{uuid.uuid4()}", {"text": "Something"}).status_code == 409

    confirmed = api("POST", "/requirements/confirm")
    assert confirmed.status_code == 200
    assert [x["code"] for x in confirmed.json()] == ["R1", "R2", "R3", "R4", "R5", "R6"]
    assert all(x["status"] == "CONFIRMED" and x["confirmed_by"] and x["confirmed_at"] for x in confirmed.json())
    progress = api("GET", "/progress").json()
    assert progress["status"] == "BundleReady"
    summaries = [e["summary"] for e in progress["log"]]
    start = summaries.index("Design the application for 6 requirements.")
    assert summaries[start:] == [
        "Design the application for 6 requirements.",
        "Design: table appointments with 5 columns, 6 API endpoints, 3 pages.",
        "The design follows the rules of the template.",
        "Skeleton written: 9 fixed files. Files for the Developer Agent: "
        "app/models/appointments.py, app/routers/appointments.py, app/schemas/appointments.py.",
        "Write the code: 3 files for 6 requirements.",
        "Code written: app/models/appointments.py, app/schemas/appointments.py, app/routers/appointments.py.",
        "Write tests for 6 requirements.",
        "5 tests written. No test for R5.",  # R5 was changed by the client, so fake mode has no test for it
        "Security scan: not blocked. 0 findings.",
        "Run 5 tests in the sandbox (test run 1).",
        "5 passed, 0 failed.",
    ]
    coverage = {r["code"]: r["coverage"] for r in api("GET", "/results").json()["requirements"]}
    assert coverage == {**dict.fromkeys(["R1", "R2", "R3", "R4", "R6"], "covered"), "R5": "uncovered"}
    assert api("PUT", f"/requirements/{r5['req_id']}", {"text": "Too late now"}).status_code == 409


def test_progress_shows_stage_tokens_and_log(api):
    p = api("GET", "/progress").json()
    assert p["status"] == "AwaitingEscalationAnswer" and p["repair_cycle"] == 0 and p["error"] is None
    assert p["tokens_used"] > 0 and 0 <= p["elapsed_s"] < 60
    assert p["log"][0]["summary"] == "Extract the requirements: 1 reference list and 5 interpretations."
    assert "R6 20%" in p["log"][1]["summary"]


def test_progress_shows_why_a_project_halted(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "llm_mode", "real")
    monkeypatch.setattr(settings, "google_api_key", None)
    headers = register_and_login(client)
    p = client.post("/api/projects", json={"client_request": REQUEST}, headers=headers).json()
    data = client.get(f"/api/projects/{p['project_id']}/progress", headers=headers).json()
    assert data["status"] == "Halted" and "GOOGLE_API_KEY" in data["error"]
    assert "Pipeline halted" in data["log"][-1]["summary"]


def test_other_clients_see_nothing(api):
    other = register_and_login(api.client, "other@example.com")
    rid = api("GET", "/requirements").json()[0]["req_id"]
    q = api("GET", "/escalations").json()[0]["escalation_id"]
    for method, path, body in [
        ("GET", "/interpretations", None), ("GET", "/requirements", None), ("GET", "/escalations", None),
        ("GET", "/progress", None), ("POST", "/requirements", {"text": "Hack it"}),
        ("PUT", f"/requirements/{rid}", {"text": "Hack it"}), ("DELETE", f"/requirements/{rid}", None),
        ("POST", "/requirements/confirm", None), ("POST", f"/escalations/{q}/answer", {"answer": "x"}),
    ]:
        assert api(method, path, body, h=other).status_code == 404, path
        assert api(method, path, body, h={}).status_code == 401, path
