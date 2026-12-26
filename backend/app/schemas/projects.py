"""Module M4 – Project API schemas – owner: Muhammad Hammad – implements FR-RQ-01 input rules, UC-02 step 2"""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings
from app.models import AppType


class ProjectCreate(BaseModel):
    app_type: AppType = AppType.BOOKING
    client_request: str = Field(description="Plain-language description, at most 5,000 characters")
    title: str | None = Field(default=None, max_length=120)

    @field_validator("client_request")
    @classmethod
    def _check_request(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Please describe the application you want.")
        if len(v) > settings.max_request_chars:
            raise ValueError(f"The description is too long (at most {settings.max_request_chars} characters).")
        return v

    @field_validator("app_type")
    @classmethod
    def _only_booking_now(cls, v: AppType) -> AppType:
        if v != AppType.BOOKING:
            raise ValueError("Only Booking applications can be created in this version.")
        return v


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    project_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    app_type: str
    client_request: str
    status: str
    config: str
    repair_cycles_used: int
    guidance_used: bool
    tokens_used: int
    created_at: datetime
