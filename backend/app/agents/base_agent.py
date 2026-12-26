"""Module M1 – Base agent – owner: Muhammad Hammad – implements FR-OR-02 (SRDS Figure 5.3: BaseAgent)

All four agents inherit from BaseAgent. It holds the shared LLMClient and checks every LLM
answer against a Pydantic schema: an invalid answer is sent back once with the error.
"""
from __future__ import annotations

import json
import uuid
from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.services.llm_client import LLMClient

T = TypeVar("T", bound=BaseModel)


class AgentError(Exception):
    """The agent could not produce a usable result (rule R13 -> Halted)."""


class InvalidAgentOutput(AgentError):
    """The LLM answer did not match the schema, also after one retry with the error."""


def extract_json(text: str) -> str:
    """Models sometimes wrap JSON in ``` fences or add a sentence: keep only the outer {...}."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else text


def _short_error(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'answer'}: {e['msg']}" for e in exc.errors()[:5])


class BaseAgent(ABC):
    def __init__(self, llm: LLMClient, project_id: uuid.UUID) -> None:
        self.llm = llm
        self.project_id = project_id

    @property
    def name(self) -> str:
        return type(self).__name__

    @abstractmethod
    def run(self, message: BaseModel) -> BaseModel:
        """Handle one message from the Orchestrator and return the reply message."""

    def ask(
        self, prompt: str, schema: type[T], *, key: str, temperature: float = 0.0, context: dict[str, Any] | None = None
    ) -> T:
        """Call the LLM and return a validated `schema` object (one retry with the error)."""
        base = (
            f"{prompt}\n\nAnswer with one JSON object only, no other text. JSON schema:\n"
            f"{json.dumps(schema.model_json_schema())}"
        )
        error = ""
        for _ in range(2):
            full = base if not error else f"{base}\n\nYour previous answer was invalid: {error}\nCorrect it."
            raw = self.llm.complete(
                full, agent=self.name, project_id=self.project_id, key=key, temperature=temperature
            )
            try:
                return schema.model_validate_json(extract_json(raw), context=context)
            except ValidationError as exc:
                error = _short_error(exc)
        raise InvalidAgentOutput(f"{self.name} returned an invalid answer twice ({key}): {error}")
