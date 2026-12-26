"""Module M3 – Template Engine tests – owner: Muhammad Hammad – FR-AR-02, FR-AR-04"""
import json

import pytest

from app.agents.base_agent import AgentError
from app.schemas.architecture import SpecContent
from app.services.llm_client import FAKE_DIR
from app.services.template_engine import TemplateEngine

CLINIC = json.loads((FAKE_DIR / "architect.json").read_text(encoding="utf-8"))["architect.design"]


def spec_with(change=None) -> SpecContent:
    raw = json.loads(json.dumps(CLINIC))
    if change:
        change(raw)
    return SpecContent.model_validate(raw)


def table(raw):
    return raw["db_schema"]["tables"][0]


def endpoints(raw):
    return raw["api_contract"]["endpoints"]


def column(**kw):
    return lambda raw: table(raw)["columns"].append({"name": "note", "type": "string", "required": False, **kw})


def endpoint(**kw):
    new = {"method": "POST", "path": "/api/appointments/{id}/confirm", "summary": "Confirm it.", **kw}
    return lambda raw: endpoints(raw).append(new)


def page(path):
    return lambda raw: raw["page_list"].append({"name": "X", "path": path, "purpose": "Test page."})


def test_the_recorded_clinic_design_is_valid():
    assert TemplateEngine().validate(spec_with()) == []


@pytest.mark.parametrize(
    "change",
    [
        column(max_length=200),
        column(type="integer", default=5),
        column(type="decimal", default=2.5),
        column(type="boolean", default=False),
        column(name="date_2", type="datetime"),
        endpoint(),
        page("/"),
        page("/appointments/{id}/edit"),
    ],
)
def test_other_valid_designs(change):
    assert TemplateEngine().validate(spec_with(change)) == []


COL = "db_schema.tables[0].columns[5]"
EP = "api_contract.endpoints[6]"


@pytest.mark.parametrize(
    "change, code, where",
    [
        # tables
        (lambda r: r["db_schema"].update(tables=[]), "LIMIT", "db_schema.tables"),
        (lambda r: r["db_schema"]["tables"].append(table(r)), "LIMIT", "db_schema.tables"),
        (lambda r: table(r).update(entity="appointment"), "NAME", "db_schema.tables[0].entity"),
        (lambda r: table(r).update(entity="Base"), "RESERVED", "db_schema.tables[0].entity"),
        # columns
        (column(type="varchar"), "TYPE", f"{COL}.type"),
        (column(name="Note"), "NAME", f"{COL}.name"),
        (column(name="class"), "NAME", f"{COL}.name"),
        (column(name="n" * 41), "NAME", f"{COL}.name"),
        (column(name="id"), "RESERVED", f"{COL}.name"),
        (column(name="metadata"), "RESERVED", f"{COL}.name"),
        (column(name="model_x"), "RESERVED", f"{COL}.name"),
        (column(name="doctor"), "DUPLICATE", f"{COL}.name"),
        (column(type="integer", max_length=5), "TYPE", COL),
        (column(max_length=501), "LIMIT", f"{COL}.max_length"),
        (column(choices=["a", "b"], default="c"), "REFERENCE", f"{COL}.default"),
        (column(type="integer", default="five"), "TYPE", f"{COL}.default"),
        (column(type="date", default="today"), "TYPE", f"{COL}.default"),
        # endpoints
        (lambda r: endpoints(r).pop(0), "MISSING", "api_contract.endpoints"),
        (lambda r: endpoints(r)[1]["body"].remove("doctor"), "MISSING", "api_contract.endpoints[1].body"),
        (endpoint(method="PATCH"), "TYPE", f"{EP}.method"),
        (endpoint(method="PUT"), "TYPE", f"{EP}.method"),
        (endpoint(path="/api/health"), "RESERVED", f"{EP}.path"),
        (endpoint(path="/api/auth/login"), "RESERVED", f"{EP}.path"),
        (endpoint(path="/api/doctors"), "NAME", f"{EP}.path"),
        (endpoint(path="/api/appointments/{id}/Confirm"), "NAME", f"{EP}.path"),
        (endpoint(path="/api/appointments/{id}/update"), "RESERVED", f"{EP}.path"),
        (endpoint(path="/api/appointments/{id}/cancel"), "DUPLICATE", EP),
        (endpoint(body=["price"]), "REFERENCE", f"{EP}.body"),
        (endpoint(roles=["admin"]), "REFERENCE", f"{EP}.roles"),
        (lambda r: endpoints(r)[0].update(body=["doctor"]), "TYPE", "api_contract.endpoints[0].body"),
        (lambda r: [endpoint(path=f"/api/appointments/{{id}}/a{i}")(r) for i in range(7)], "LIMIT", "api_contract.endpoints"),
        (lambda r: r["api_contract"]["roles"].append("Front Desk"), "NAME", "api_contract.roles[2]"),
        # pages
        (lambda r: r.update(page_list=[]), "LIMIT", "page_list"),
        (page("appointments"), "NAME", "page_list[3].path"),
        (page("/api/x"), "RESERVED", "page_list[3].path"),
        (page("/appointments"), "DUPLICATE", "page_list[3].path"),
    ],
)
def test_every_broken_rule_gives_one_structured_error(change, code, where):
    errors = TemplateEngine().validate(spec_with(change))
    assert [(e.code, e.where) for e in errors] == [(code, where)]
    assert errors[0].message


@pytest.mark.parametrize(
    "change, code, where",
    [
        (lambda r: table(r).update(name="Appointments"), "NAME", "db_schema.tables[0].name"),
        (lambda r: table(r).update(name="../evil"), "NAME", "db_schema.tables[0].name"),
        (lambda r: table(r).update(name="auth"), "RESERVED", "db_schema.tables[0].name"),
        (lambda r: table(r).update(columns=[]), "LIMIT", "db_schema.tables[0].columns"),
    ],
)
def test_a_wrong_table_is_reported_first_and_then_what_depends_on_it(change, code, where):
    errors = TemplateEngine().validate(spec_with(change))
    assert (errors[0].code, errors[0].where) == (code, where)
    assert all(e.where.startswith("api_contract") for e in errors[1:])


def test_all_errors_are_reported_together():
    def change(raw):
        column(type="varchar")(raw)
        endpoint(roles=["admin"])(raw)
        page("x")(raw)

    assert [e.code for e in TemplateEngine().validate(spec_with(change))] == ["TYPE", "REFERENCE", "NAME"]


def test_skeleton_has_fixed_files_and_files_for_the_developer():
    files = {f.path: f for f in TemplateEngine().skeleton(spec_with(), "BOOKING")}
    assert [p for p, f in files.items() if f.developer] == [
        "app/models/appointments.py", "app/routers/appointments.py", "app/schemas/appointments.py",
    ]
    assert {"app/main.py", "app/db.py", "app/auth.py", "tests/conftest.py", "pytest.ini"} <= set(files)
    for f in files.values():
        if f.path.endswith(".py"):
            compile(f.content, f.path, "exec")
    assert "class Appointment(Base)" in files["app/models/appointments.py"].content
    router = files["app/routers/appointments.py"].content
    for name in ("list", "create", "get", "update", "delete", "cancel"):
        assert f"def {name}_appointments(" in router


def test_free_text_of_the_llm_cannot_break_out_of_the_comments():
    def change(raw):
        endpoints(raw)[0]["summary"] = 'x"""\nimport os\nos.system("dir")  # \\'
        table(raw)["columns"][0]["choices"] = ['"""\nimport os\n"""', "$entity"]

    for f in TemplateEngine().skeleton(spec_with(change), "BOOKING"):
        if f.path.endswith(".py"):
            compile(f.content, f.path, "exec")
        assert "\nimport os\nos.system" not in f.content


def test_unknown_application_type():
    with pytest.raises(AgentError, match="no template"):
        TemplateEngine().skeleton(spec_with(), "INVENTORY")


@pytest.mark.docker
def test_the_skeleton_really_runs_in_the_sandbox(tmp_path):
    """The generated application starts; unfinished functions answer 501; roles are checked."""
    from app.services.sandbox_runner import SandboxRunner

    engine = TemplateEngine()
    engine.write(engine.skeleton(spec_with(), "BOOKING"), tmp_path)
    (tmp_path / "tests" / "test_skeleton.py").write_text(
        """import pytest

@pytest.mark.req("R1")
def test_skeleton(client, as_user):
    url = "/api/appointments"
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get(url).status_code == 401
    assert client.get(url, headers=as_user("Sara", "patient")).status_code == 501
    assert client.delete(url + "/1", headers=as_user("Sara", "patient")).status_code == 403
    assert client.post(url + "/1/cancel", headers=as_user("Ali", "receptionist")).status_code == 501
""",
        encoding="utf-8",
    )
    result = SandboxRunner().run(tmp_path, ["python", "-m", "pytest", "--junitxml=junit.xml"])
    assert result.exit_code == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout
    assert result.junit_report
