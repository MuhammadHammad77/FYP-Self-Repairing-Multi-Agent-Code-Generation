"""Shared base – database schema test – owner: Muhammad Hammad – checks SRDS Figure 5.4

The expected list below is copied from the entity relationship diagram (Figure 5.4).
Each column: (name, type, primary key, nullable, foreign key "table.column" or None, unique).
"""
from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text, Uuid, inspect

from app.core.db import Base, engine

U, V, T, I, F, B, D, J = Uuid, String, Text, Integer, Float, Boolean, DateTime, JSON

# fmt: off
EXPECTED = {
    "users": [
        ("user_id", U, True, False, None, False), ("name", V, False, False, None, False),
        ("email", V, False, False, None, True), ("password_hash", V, False, False, None, False),
        ("role", V, False, False, None, False), ("created_at", D, False, False, None, False),
    ],
    "settings": [
        ("settings_id", I, True, False, None, False), ("threshold", F, False, False, None, False),
        ("n_samples", I, False, False, None, False), ("max_repair_cycles", I, False, False, None, False),
        ("sandbox_timeout_s", I, False, False, None, False), ("token_budget", I, False, False, None, False),
        ("updated_at", D, False, False, None, False), ("updated_by", U, False, True, "users.user_id", False),
    ],
    "evaluation_runs": [
        ("eval_run_id", U, True, False, None, False), ("started_by", U, False, False, "users.user_id", False),
        ("config", V, False, False, None, False), ("started_at", D, False, False, None, False),
    ],
    "evaluation_results": [
        ("result_id", U, True, False, None, False),
        ("eval_run_id", U, False, False, "evaluation_runs.eval_run_id", False),
        ("spec_id", U, False, False, "benchmark_specs.spec_id", False),
        ("project_id", U, False, True, "projects.project_id", True),
        ("build_success", B, False, False, None, False), ("acceptance_pass_rate", F, False, False, None, False),
        ("requirement_coverage", F, False, False, None, False), ("coverage_accuracy", F, False, False, None, False),
        ("useful_question_rate", F, False, True, None, False), ("repair_cycles", I, False, False, None, False),
        ("questions", I, False, False, None, False), ("time_s", F, False, False, None, False),
        ("tokens", I, False, False, None, False), ("cost", F, False, False, None, False),
    ],
    "benchmark_specs": [
        ("spec_id", U, True, False, None, False), ("name", V, False, False, None, False),
        ("app_type", V, False, False, None, False), ("description", T, False, False, None, False),
        ("scripted_answers", J, False, False, None, False), ("acceptance_tests", T, False, False, None, False),
    ],
    "projects": [
        ("project_id", U, True, False, None, False), ("user_id", U, False, False, "users.user_id", False),
        ("title", V, False, False, None, False), ("app_type", V, False, False, None, False),
        ("client_request", T, False, False, None, False), ("status", V, False, False, None, False),
        ("config", V, False, False, None, False), ("repair_cycles_used", I, False, False, None, False),
        ("guidance_used", B, False, False, None, False), ("tokens_used", I, False, False, None, False),
        ("created_at", D, False, False, None, False),
    ],
    "requirements": [
        ("req_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("code", V, False, False, None, False), ("text", T, False, False, None, False),
        ("category", V, False, False, None, False), ("confidence", F, False, False, None, False),
        ("status", V, False, False, None, False), ("confirmed_by", U, False, True, "users.user_id", False),
        ("confirmed_at", D, False, True, None, False),
    ],
    "escalations": [
        ("escalation_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("req_id", U, False, True, "requirements.req_id", False), ("kind", V, False, False, None, False),
        ("question", T, False, False, None, False), ("answer", T, False, True, None, False),
        ("answered_by", U, False, True, "users.user_id", False), ("answered_at", D, False, True, None, False),
    ],
    "test_cases": [
        ("test_id", U, True, False, None, False), ("req_id", U, False, False, "requirements.req_id", False),
        ("name", V, False, False, None, False), ("code", T, False, False, None, False),
    ],
    "test_results": [
        ("result_id", U, True, False, None, False), ("run_id", U, False, False, "test_runs.run_id", False),
        ("test_id", U, False, False, "test_cases.test_id", False), ("status", V, False, False, None, False),
        ("message", T, False, True, None, False),
    ],
    "test_runs": [
        ("run_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("cycle", I, False, False, None, False), ("passed", I, False, False, None, False),
        ("failed", I, False, False, None, False), ("exit_code", I, False, False, None, False),
        ("created_at", D, False, False, None, False),
    ],
    "repair_cycles": [
        ("repair_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("run_id", U, False, True, "test_runs.run_id", True),  # NULL for a SECURITY_BLOCK repair
        ("cycle", I, False, False, None, False), ("failure_class", V, False, False, None, False),
        ("resolved", B, False, False, None, False),
    ],
    "interpretations": [
        ("interp_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("sample_no", I, False, False, None, False), ("content", J, False, False, None, False),
    ],
    "architecture_specs": [
        ("spec_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", True),
        ("db_schema", J, False, False, None, False), ("api_contract", J, False, False, None, False),
        ("page_list", J, False, False, None, False),
    ],
    "staging_bundles": [
        ("bundle_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", True),
        ("archive_path", V, False, False, None, False), ("demo_url", V, False, True, None, False),
    ],
    "code_files": [
        ("file_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("path", V, False, False, None, False), ("content", T, False, False, None, False),
        ("version", I, False, False, None, False), ("repair_cycle", I, False, False, None, False),
    ],
    "agent_messages": [
        ("message_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("sender", V, False, False, None, False), ("receiver", V, False, False, None, False),
        ("payload", J, False, False, None, False), ("created_at", D, False, False, None, False),
    ],
    "llm_calls": [
        ("call_id", U, True, False, None, False), ("project_id", U, False, False, "projects.project_id", False),
        ("agent", V, False, False, None, False), ("tokens", I, False, False, None, False),
        ("latency_ms", I, False, False, None, False), ("cost", F, False, False, None, False),
        ("created_at", D, False, False, None, False),
    ],
}
COMPOSITE_UNIQUE = {
    "requirements": {("project_id", "code")},
    "test_results": {("run_id", "test_id")},
    "code_files": {("project_id", "path", "version")},
}
# fmt: on


def test_exactly_the_18_tables_of_figure_5_4():
    assert len(EXPECTED) == 18
    assert set(Base.metadata.tables) == set(EXPECTED)
    assert set(inspect(engine).get_table_names()) == set(EXPECTED)


def test_columns_types_keys_and_nullability_match_figure_5_4():
    for table_name, columns in EXPECTED.items():
        table = Base.metadata.tables[table_name]
        assert [c.name for c in table.columns] == [c[0] for c in columns], table_name
        for name, typ, pk, nullable, fk, unique in columns:
            col = table.columns[name]
            where = f"{table_name}.{name}"
            assert isinstance(col.type, typ), f"{where}: {col.type!r} is not {typ.__name__}"
            assert col.primary_key == pk, f"{where}: primary key"
            assert col.nullable == nullable, f"{where}: nullable"
            fks = {f"{f.column.table.name}.{f.column.name}" for f in col.foreign_keys}
            assert fks == ({fk} if fk else set()), f"{where}: foreign key {fks}"
            assert bool(col.unique) == unique, f"{where}: unique"


def test_composite_unique_keys_match_figure_5_4():
    insp = inspect(engine)
    for table_name in EXPECTED:
        found = {tuple(u["column_names"]) for u in insp.get_unique_constraints(table_name) if len(u["column_names"]) > 1}
        assert found == COMPOSITE_UNIQUE.get(table_name, set()), table_name


def test_foreign_keys_exist_in_the_real_database():
    insp = inspect(engine)
    for table_name, columns in EXPECTED.items():
        real = {
            (fk["constrained_columns"][0], f"{fk['referred_table']}.{fk['referred_columns'][0]}")
            for fk in insp.get_foreign_keys(table_name)
        }
        expected = {(c[0], c[4]) for c in columns if c[4]}
        assert real == expected, table_name


def test_repair_cycle_without_test_run_is_allowed(client):
    """A SECURITY_BLOCK repair has no test run, so repair_cycles.run_id must accept NULL."""
    from app.core.db import SessionLocal
    from app.models import FailureClass, Project, RepairCycle, User

    with SessionLocal() as db:
        user = User(name="A", email="a@example.com", password_hash="x")
        db.add(user)
        db.flush()
        project = Project(user_id=user.user_id, title="t", app_type="BOOKING", client_request="r")
        db.add(project)
        db.flush()
        db.add(RepairCycle(project_id=project.project_id, run_id=None, cycle=1,
                           failure_class=FailureClass.SECURITY_BLOCK.value))
        db.commit()
        assert db.query(RepairCycle).one().run_id is None


def test_default_settings_row_has_srds_values():
    from app.core.db import SessionLocal
    from app.models import Settings

    with SessionLocal() as db:
        row = db.get(Settings, 1)
        assert (row.threshold, row.n_samples, row.max_repair_cycles, row.sandbox_timeout_s, row.token_budget) == (
            0.6, 5, 3, 300, 300_000)
