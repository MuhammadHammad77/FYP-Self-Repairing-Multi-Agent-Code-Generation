"""Module M3 – Template Engine – owner: Muhammad Hammad – implements FR-AR-02, FR-AR-04 (SRDS Figure 5.3: TemplateEngine)

validate: checks a specification against the rules of the fixed template (types, names, reserved
          routes) and returns structured errors. No error = the specification can be used.
skeleton: fills the template of the application type and returns the skeleton files. Some files are
          fixed; the Developer Agent (M5) writes its code into the others.

The templates are in app/templates/<app type>/. A file name with "entity" is the file of the table.
"""
from __future__ import annotations

import keyword
import re
from collections.abc import Iterator
from pathlib import Path
from string import Template

from app.agents.base_agent import AgentError
from app.schemas.architecture import Column, Endpoint, SkeletonFile, SpecContent, SpecError, Table

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"

COLUMN_TYPES = ("string", "text", "integer", "decimal", "boolean", "date", "time", "datetime")
# Python types of a default value. Dates and times cannot have a default.
DEFAULT_TYPES = {"string": (str,), "text": (str,), "integer": (int,), "decimal": (int, float), "boolean": (bool,)}
METHODS = ("GET", "POST", "PUT", "DELETE")
AUTO_COLUMNS = ("id", "created_at")  # every table gets them from the template
# These names would hide something of SQLAlchemy, Pydantic or the template itself.
RESERVED_COLUMNS = {*AUTO_COLUMNS, "metadata", "registry", "query", "json", "dict", "copy", "schema", "validate", "construct"}
RESERVED_TABLES = {"health", "auth", "docs", "redoc", "openapi", "app", "engine", "router"}
RESERVED_ENTITIES = {"Base", "BaseModel", "ConfigDict", "CurrentUser", "Mapped"}
RESERVED_ROUTES = ("/api/health", "/api/auth", "/docs", "/redoc", "/openapi.json")
RESERVED_ACTIONS = {"list", "create", "get", "update", "delete"}
MAX_TABLES = 1  # 30% demo: one CRUD module (SRDS: booking vertical slice)
MAX_COLUMNS = 20
MAX_ENDPOINTS = 12
MAX_PAGES = 10
MAX_STRING = 500

SNAKE = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*")
PASCAL = re.compile(r"[A-Z][A-Za-z0-9]*")
PAGE_PATH = re.compile(r"/|(/([a-z0-9]+(-[a-z0-9]+)*|\{id\}))+")
MAX_NAME = 40


def _name_error(name: str, pattern: re.Pattern, style: str) -> str | None:
    if not pattern.fullmatch(name) or len(name) > MAX_NAME:
        return f"'{name}' must be {style} and at most {MAX_NAME} characters."
    if keyword.iskeyword(name) or keyword.issoftkeyword(name):
        return f"'{name}' is a Python keyword."
    return None


def handler_name(ep: Endpoint, table: Table) -> str:
    """Function name of an endpoint in the router, e.g. list_appointments or cancel_appointments."""
    rest = ep.path.removeprefix(f"/api/{table.name}")
    if rest == "":
        return f"{'list' if ep.method == 'GET' else 'create'}_{table.name}"
    if rest == "/{id}":
        return f"{ {'GET': 'get', 'PUT': 'update', 'DELETE': 'delete'}[ep.method] }_{table.name}"
    return f"{rest.removeprefix('/{id}/')}_{table.name}"


class TemplateEngine:
    def __init__(self, templates_dir: Path = TEMPLATES_DIR) -> None:
        self.templates_dir = templates_dir

    # ================================================================ FR-AR-02
    def validate(self, spec: SpecContent) -> list[SpecError]:
        errors: list[SpecError] = []

        def add(code: str, where: str, message: str) -> None:
            errors.append(SpecError(code=code, where=where, message=message))

        tables = spec.db_schema.tables
        if len(tables) != MAX_TABLES:
            add("LIMIT", "db_schema.tables", f"Exactly {MAX_TABLES} table is needed, but there are {len(tables)}.")
        for i, table in enumerate(tables[:MAX_TABLES]):
            self._check_table(table, f"db_schema.tables[{i}]", add)
            self._check_endpoints(spec, table, add)
        self._check_roles(spec, add)
        self._check_pages(spec, add)
        return errors

    @staticmethod
    def _check_table(table: Table, where: str, add) -> None:
        if err := _name_error(table.name, SNAKE, "snake_case"):
            add("NAME", f"{where}.name", err)
        elif table.name in RESERVED_TABLES:
            add("RESERVED", f"{where}.name", f"The table name '{table.name}' is reserved.")
        if err := _name_error(table.entity, PASCAL, "PascalCase"):
            add("NAME", f"{where}.entity", err)
        elif table.entity in RESERVED_ENTITIES:
            add("RESERVED", f"{where}.entity", f"The class name '{table.entity}' is reserved.")

        if not 1 <= len(table.columns) <= MAX_COLUMNS:
            add("LIMIT", f"{where}.columns", f"A table needs 1 to {MAX_COLUMNS} columns, but it has {len(table.columns)}.")
        seen = set()
        for i, col in enumerate(table.columns):
            at = f"{where}.columns[{i}]"
            if err := _name_error(col.name, SNAKE, "snake_case"):
                add("NAME", f"{at}.name", err)
            elif col.name in RESERVED_COLUMNS or col.name.startswith("model_"):
                add("RESERVED", f"{at}.name", f"The column name '{col.name}' is reserved.")
            if col.name in seen:
                add("DUPLICATE", f"{at}.name", f"The column '{col.name}' exists twice.")
            seen.add(col.name)
            TemplateEngine._check_type(col, at, add)

    @staticmethod
    def _check_type(col: Column, at: str, add) -> None:
        if col.type not in COLUMN_TYPES:
            add("TYPE", f"{at}.type", f"'{col.type}' is not allowed. Allowed types: {', '.join(COLUMN_TYPES)}.")
            return
        if col.type != "string" and (col.max_length is not None or col.choices):
            add("TYPE", at, "max_length and choices are only allowed for the type string.")
        if col.type == "string" and col.max_length is not None and not 1 <= col.max_length <= MAX_STRING:
            add("LIMIT", f"{at}.max_length", f"max_length must be 1 to {MAX_STRING}.")
        if col.default is not None and type(col.default) not in DEFAULT_TYPES.get(col.type, ()):
            add("TYPE", f"{at}.default", f"The default '{col.default}' does not fit the type {col.type}.")
        elif col.choices and col.default is not None and col.default not in col.choices:
            add("REFERENCE", f"{at}.default", f"The default '{col.default}' is not one of the choices.")

    @staticmethod
    def _check_endpoints(spec: SpecContent, table: Table, add) -> None:
        endpoints = spec.api_contract.endpoints
        base = f"/api/{table.name}"
        crud = {("GET", base), ("POST", base), ("GET", f"{base}/{{id}}"), ("PUT", f"{base}/{{id}}"), ("DELETE", f"{base}/{{id}}")}
        columns = {c.name for c in table.columns}
        if len(endpoints) > MAX_ENDPOINTS:
            add("LIMIT", "api_contract.endpoints", f"At most {MAX_ENDPOINTS} endpoints are allowed.")
        seen = set()
        for i, ep in enumerate(endpoints):
            at = f"api_contract.endpoints[{i}]"
            route = (ep.method, ep.path)
            action = re.fullmatch(re.escape(base) + r"/\{id\}/([^/]+)", ep.path)
            if ep.method not in METHODS:
                add("TYPE", f"{at}.method", f"'{ep.method}' is not allowed. Allowed methods: {', '.join(METHODS)}.")
            elif any(ep.path == r or ep.path.startswith(r + "/") for r in RESERVED_ROUTES):
                add("RESERVED", f"{at}.path", f"The route '{ep.path}' is reserved.")
            elif action:
                name = action.group(1)
                if err := _name_error(name, SNAKE, "snake_case"):
                    add("NAME", f"{at}.path", err)
                elif name in RESERVED_ACTIONS:
                    add("RESERVED", f"{at}.path", f"The action name '{name}' is reserved.")
                if ep.method != "POST":
                    add("TYPE", f"{at}.method", f"An action such as '{ep.path}' must use POST.")
                route = ("POST", ep.path)
            elif route not in crud:
                add("NAME", f"{at}.path", f"'{ep.method} {ep.path}' does not fit the template. Use {base}, {base}/{{id}} or {base}/{{id}}/<action>.")
            if route in seen:
                add("DUPLICATE", at, f"The endpoint '{ep.method} {ep.path}' exists twice.")
            seen.add(route)
            for name in ep.body:
                if name not in columns:
                    add("REFERENCE", f"{at}.body", f"The column '{name}' is not in the table '{table.name}'.")
            if ep.method in ("GET", "DELETE") and ep.body:
                add("TYPE", f"{at}.body", f"{ep.method} must not have a body.")
            if route == ("POST", base):
                for col in table.columns:
                    if col.required and col.default is None and col.name not in ep.body:
                        add("MISSING", f"{at}.body", f"The required column '{col.name}' needs a default or must be in the body.")
            for role in ep.roles:
                if role not in spec.api_contract.roles:
                    add("REFERENCE", f"{at}.roles", f"The role '{role}' is not in api_contract.roles.")
        for method, path in sorted(crud - seen):
            add("MISSING", "api_contract.endpoints", f"The endpoint '{method} {path}' is missing.")

    @staticmethod
    def _check_roles(spec: SpecContent, add) -> None:
        for i, role in enumerate(spec.api_contract.roles):
            if err := _name_error(role, SNAKE, "snake_case"):
                add("NAME", f"api_contract.roles[{i}]", err)

    @staticmethod
    def _check_pages(spec: SpecContent, add) -> None:
        pages = spec.page_list
        if not 1 <= len(pages) <= MAX_PAGES:
            add("LIMIT", "page_list", f"1 to {MAX_PAGES} pages are needed, but there are {len(pages)}.")
        seen = set()
        for i, page in enumerate(pages):
            at = f"page_list[{i}].path"
            if not PAGE_PATH.fullmatch(page.path):
                add("NAME", at, f"'{page.path}' must look like /appointments or /appointments/new.")
            elif page.path == "/api" or page.path.startswith("/api/") or page.path in RESERVED_ROUTES:
                add("RESERVED", at, f"The route '{page.path}' is reserved.")
            if page.path in seen:
                add("DUPLICATE", at, f"The page '{page.path}' exists twice.")
            seen.add(page.path)

    # ================================================================ FR-AR-04
    def skeleton(self, spec: SpecContent, app_type: str) -> list[SkeletonFile]:
        """The files of the generated application. The specification must be valid."""
        root = self.templates_dir / app_type.lower()
        sources = sorted(root.rglob("*.tmpl"))
        if not sources:
            raise AgentError(f"There is no template for the application type {app_type}.")
        table = spec.db_schema.tables[0]
        values = {
            "table": table.name,
            "entity": table.entity,
            "columns": "\n".join(f"    - {_describe(c)}" for c in table.columns),
            "endpoints": "\n\n\n".join(_stubs(spec, table)),
        }
        files = []
        for source in sources:
            name = source.relative_to(root).as_posix().removesuffix(".tmpl")
            developer = source.name.startswith("entity.")
            content = Template(source.read_text(encoding="utf-8")).substitute(values)
            files.append(SkeletonFile(path=name.replace("entity.", f"{table.name}."), content=content, developer=developer))
        return files

    @staticmethod
    def write(files: list[SkeletonFile], workspace: Path) -> None:
        """Write the files into the workspace folder of the project."""
        for f in files:
            target = workspace / f.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f.content, encoding="utf-8", newline="\n")


def _describe(c: Column) -> str:
    parts = [c.type, "required" if c.required else "optional"]
    if c.max_length:
        parts.append(f"at most {c.max_length} characters")
    if c.choices:
        parts.append(f"one of {_safe(', '.join(c.choices))}")
    if c.default is not None:
        parts.append(f"default {_safe(str(c.default))}")
    return f"{c.name}: {', '.join(parts)}"


def _safe(text: str) -> str:
    """Free text of the LLM goes into comments of the skeleton: keep it on one line, inside the docstring."""
    return " ".join(text.split()).replace("\\", "/").replace('"', "'")


def _stubs(spec: SpecContent, table: Table) -> Iterator[str]:
    """One unfinished function per endpoint. It answers 501 until the Developer Agent writes it."""
    base = f"/api/{table.name}"
    for ep in spec.api_contract.endpoints:
        args = [f'"{ep.path.removeprefix(base)}"']
        if (ep.method, ep.path) == ("POST", base):
            args.append("status_code=201")
        elif ep.method == "DELETE":
            args.append("status_code=204")
        if ep.roles:
            args.append(f"dependencies=[Depends(require_role({', '.join(repr(r) for r in ep.roles)}))]")
        params = "id: int" if "{id}" in ep.path else ""
        body = f"\n    # Body: {', '.join(ep.body)}" if ep.body else ""
        yield (
            f"@router.{ep.method.lower()}({', '.join(args)})\n"
            f"def {handler_name(ep, table)}({params}):\n"
            f'    """{_safe(ep.summary)}"""{body}\n'
            f'    raise HTTPException(501, "Not written yet.")'
        )
