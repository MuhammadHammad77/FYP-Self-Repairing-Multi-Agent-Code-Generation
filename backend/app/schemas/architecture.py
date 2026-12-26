"""Module M3 – Architecture schemas – owner: Muhammad Hammad – implements FR-AR-01, FR-AR-02

SpecContent is what the Architect Agent returns: database schema, API contract (a small part of
OpenAPI) and page list. Its three parts are stored in the table architecture_specs. Here only the
structure is checked; the rules of the fixed template are checked by the TemplateEngine.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


# ---------------------------------------------------------------- the specification
class Column(BaseModel):
    name: str
    type: str
    required: bool = True
    max_length: int | None = None  # only for type string
    choices: list[str] = []  # only for type string: the allowed values
    default: str | int | float | bool | None = None  # value when the client sends nothing


class Table(BaseModel):
    name: str  # snake_case, plural: appointments
    entity: str  # class name of one record: Appointment
    columns: list[Column]


class DbSchema(BaseModel):
    tables: list[Table]


class Endpoint(BaseModel):
    method: str
    path: str
    summary: str = Field(min_length=3, max_length=200)
    roles: list[str] = []  # who may call it; empty = everybody
    body: list[str] = []  # columns that the request contains


class ApiContract(BaseModel):
    roles: list[str] = []  # user roles of the generated application
    endpoints: list[Endpoint]


class Page(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    path: str
    purpose: str = Field(min_length=3, max_length=200)


class SpecContent(BaseModel):
    db_schema: DbSchema
    api_contract: ApiContract
    page_list: list[Page]


# ---------------------------------------------------------------- messages
class ConfirmedRequirement(BaseModel):
    code: str
    text: str
    category: str


class SpecError(BaseModel):
    """One structured error of the TemplateEngine."""

    code: str  # TYPE, NAME, RESERVED, DUPLICATE, MISSING, LIMIT or REFERENCE
    where: str  # for example db_schema.tables[0].columns[2].type
    message: str

    def __str__(self) -> str:
        return f"{self.where}: {self.message}"


class DesignRequest(BaseModel):
    """Orchestrator -> ArchitectAgent. With `previous` and `errors` it is a correction."""

    app_type: str
    requirements: list[ConfirmedRequirement] = Field(min_length=1)
    previous: SpecContent | None = None
    errors: list[SpecError] = []


class ValidationReport(BaseModel):
    """TemplateEngine -> Orchestrator."""

    errors: list[SpecError]


class SkeletonFile(BaseModel):
    path: str  # relative, with forward slashes
    content: str
    developer: bool  # True: the Developer Agent writes this file; False: fixed file of the template


class SkeletonReport(BaseModel):
    """TemplateEngine -> Orchestrator: the files that were written (contents are in code_files)."""

    fixed: list[str]
    developer: list[str]
