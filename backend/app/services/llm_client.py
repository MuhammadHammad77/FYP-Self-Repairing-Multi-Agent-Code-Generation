"""Shared base – LLM client (fake + Google Gemini) – owner: Muhammad Hammad – implements FR-OR-06, FR-OR-07 (token budget), UC-02 exception

The only way agents talk to the language model (SRDS 4.3.2: "the model is accessed through
one LLM client"). Two modes, chosen with LLM_MODE in .env:

- fake (default): answers come from recorded JSON files in app/fake_llm/. No internet, no key.
- real: Google Gemini through langchain-google-genai (model name in GEMINI_MODEL).

Every call is logged in the llm_calls table (agent, tokens, latency, cost) and added to the
project's tokens_used. Before each call the token budget (default 300,000) is checked.
Provider errors (e.g. rate limits) are retried 3 times with exponential back-off; after that
LLMUnavailableError is raised and the orchestrator moves the pipeline to Halted.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import LLMCall, Project
from app.models import Settings as SettingsRow

logger = logging.getLogger("app.llm")

FAKE_DIR = Path(__file__).resolve().parents[1] / "fake_llm"
EMBED_DIM = 256
# Gemini Embedding 2 gets the task as text in front of the sentence.
SIMILARITY_TASK = "task: sentence similarity | query: "


# ------------------------------------------------------------------ errors
class LLMError(Exception):
    """Base class of LLM client errors."""


class LLMConfigError(LLMError):
    """Wrong configuration (e.g. real mode without GOOGLE_API_KEY). Not retried."""


class LLMUnavailableError(LLMError):
    """Provider still failing after all retries (platform error -> Halted, rule R13)."""


class TokenBudgetExceeded(LLMError):
    """The project used its token budget (rule R13 -> Halted)."""


class FakeResponseMissing(LLMConfigError):
    """Fake mode has no recorded response for this key."""


# ------------------------------------------------------------------ providers
class Provider(Protocol):
    name: str

    def complete(self, prompt: str, *, key: str, temperature: float) -> tuple[str, int]:
        """Return (text, tokens used)."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


def estimate_tokens(*texts: str) -> int:
    """Rough token count (about 4 characters per token), used in fake mode."""
    return max(1, sum(len(t) for t in texts) // 4)


def _words(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words]  # "bookings" ~ "booking"


def hashed_embedding(text: str, dim: int = EMBED_DIM) -> list[float]:
    """Offline embedding for fake mode: a normalised bag of words (and word pairs) hashed into `dim` slots.

    Texts that share words get a high cosine similarity, so same_meaning can be tested without internet.
    """
    vec = [0.0] * dim
    words = _words(text)
    grams = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
    for g in grams:
        h = int(hashlib.md5(g.encode("utf-8")).hexdigest(), 16)
        vec[h % dim] += 1.0 if (h >> 8) % 2 == 0 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class FakeProvider:
    """Returns recorded responses. Every *.json file in app/fake_llm maps keys to response texts.

    A value can be a string (the response) or an object {"response": "..."}; objects are
    turned into JSON text, so recordings can be written as readable JSON.

    {{answer:R5}} in a recording is replaced by the client's real answer (the line "Answer for R5: ..."
    of the prompt), so the demo follows what the client chose also in fake mode.

    Recordings can also have parts that depend on the prompt (_render):
    - {"_if": "regex", ...} in a list: the item is left out when the regex is not found in the prompt.
    - {"_lines": [...]}: a list of text lines, joined to one text (readable program code).
    - {{find:regex}} is replaced by group 1 of the match.
    So a recorded test is used only when its requirement is really in the client's list.
    """

    name = "fake"

    def __init__(self, directory: Path = FAKE_DIR) -> None:
        self.responses: dict[str, object] = {}
        for path in sorted(directory.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            for key, value in data.items():
                if key.startswith("_"):
                    continue  # comments
                self.responses[key] = value

    def complete(self, prompt: str, *, key: str, temperature: float) -> tuple[str, int]:
        if key not in self.responses:
            raise FakeResponseMissing(f"Fake mode has no recorded response for '{key}'.")
        value = self._render(self.responses[key], prompt)
        text = value if isinstance(value, str) else json.dumps(value)
        text = re.sub(r"\{\{answer:(\w+)\}\}", lambda m: self._answer(prompt, m.group(1)), text)
        return text, estimate_tokens(prompt, text)

    @classmethod
    def _render(cls, value: object, prompt: str) -> object:
        if isinstance(value, list):
            used = [v for v in value if not (isinstance(v, dict) and "_if" in v) or re.search(v["_if"], prompt, re.M)]
            return [cls._render(v, prompt) for v in used]
        if isinstance(value, dict):
            if "_lines" in value:
                return "\n".join(cls._render(value["_lines"], prompt))
            return {k: cls._render(v, prompt) for k, v in value.items() if k != "_if"}
        if isinstance(value, str):
            return re.sub(r"\{\{find:(.+?)\}\}", lambda m: cls._find(m.group(1), prompt), value)
        return value

    @staticmethod
    def _find(pattern: str, prompt: str) -> str:
        found = re.search(pattern, prompt, re.M)
        return found.group(1) if found else ""

    @staticmethod
    def _answer(prompt: str, code: str) -> str:
        found = re.search(rf"^Answer for {code}: (.+)$", prompt, re.MULTILINE)
        return json.dumps(found.group(1) if found else "not asked")[1:-1]  # escaped for use inside JSON

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [hashed_embedding(t) for t in texts]


class GeminiProvider:
    """Google Gemini through LangChain. Created only in real mode."""

    name = "gemini"

    def __init__(self) -> None:
        if settings.google_api_key is None or not settings.google_api_key.get_secret_value():
            raise LLMConfigError("LLM_MODE=real needs GOOGLE_API_KEY in the .env file.")
        self._key = settings.google_api_key.get_secret_value()

    def complete(self, prompt: str, *, key: str, temperature: float) -> tuple[str, int]:
        from langchain_google_genai import ChatGoogleGenerativeAI

        model = ChatGoogleGenerativeAI(
            model=settings.gemini_model, temperature=temperature, google_api_key=self._key, max_retries=0,
            timeout=settings.llm_timeout_s,
        )
        message = model.invoke(prompt)
        text = message.text if isinstance(getattr(message, "text", None), str) else str(message.content)
        usage = getattr(message, "usage_metadata", None) or {}
        tokens = int(usage.get("total_tokens") or estimate_tokens(prompt, text))
        return text, tokens

    def embed(self, texts: list[str]) -> list[list[float]]:
        from google.genai import Client
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        model = GoogleGenerativeAIEmbeddings(model=settings.embedding_model, google_api_key=self._key)
        # LangChain has no time limit setting for embeddings, so its Google client is replaced by one that has it.
        model.client = Client(api_key=self._key, http_options={"timeout": int(settings.llm_timeout_s * 1000)})
        return model.embed_documents([SIMILARITY_TASK + t for t in texts])


def make_provider(mode: str | None = None) -> Provider:
    mode = (mode or settings.llm_mode).lower()
    if mode == "fake":
        return FakeProvider()
    if mode == "real":
        return GeminiProvider()
    raise LLMConfigError(f"Unknown LLM_MODE '{mode}' (use 'fake' or 'real').")


# ------------------------------------------------------------------ client
class LLMClient:
    """SRDS class LLMClient: complete(prompt, schema, temperature) -> String."""

    def __init__(
        self,
        provider: Provider | None = None,
        session_factory: sessionmaker = SessionLocal,
        sleep: Callable[[float], None] = time.sleep,
        max_retries: int | None = None,
        backoff_base_s: float | None = None,
    ) -> None:
        self.provider = provider or make_provider()
        self.session_factory = session_factory
        self.sleep = sleep
        self.max_retries = settings.llm_max_retries if max_retries is None else max_retries
        self.backoff_base_s = settings.llm_backoff_base_s if backoff_base_s is None else backoff_base_s

    # -------------------------------------------------- budget and logging
    def _token_budget(self, db: Session) -> int:
        row = db.get(SettingsRow, 1)
        return row.token_budget if row is not None else settings.token_budget

    def check_budget(self, project_id: uuid.UUID) -> None:
        with self.session_factory() as db:
            project = db.get(Project, project_id)
            if project is None:
                raise LLMError(f"Project {project_id} does not exist.")
            budget = self._token_budget(db)
            if project.tokens_used >= budget:
                raise TokenBudgetExceeded(
                    f"Token budget reached ({project.tokens_used} of {budget} tokens)."
                )

    def _log_call(self, project_id: uuid.UUID, agent: str, tokens: int, latency_ms: int) -> None:
        with self.session_factory() as db:
            db.add(
                LLMCall(
                    project_id=project_id,
                    agent=agent,
                    tokens=tokens,
                    latency_ms=latency_ms,
                    cost=round(tokens / 1000 * settings.llm_cost_per_1k_tokens, 6),
                )
            )
            project = db.get(Project, project_id)
            if project is not None:
                project.tokens_used += tokens
            db.commit()

    # -------------------------------------------------- calls
    def _with_retries(self, project_id: uuid.UUID, agent: str, call: Callable[[], tuple[object, int]]):
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            started = time.monotonic()
            try:
                result, tokens = call()
            except LLMConfigError:
                raise
            except Exception as exc:  # rate limit, timeout, provider error
                latency = int((time.monotonic() - started) * 1000)
                self._log_call(project_id, agent, 0, latency)
                last_error = exc
                logger.warning("LLM call failed (agent=%s, attempt %d): %s", agent, attempt + 1, type(exc).__name__)
                if attempt < self.max_retries:
                    self.sleep(self.backoff_base_s * (2**attempt))
                continue
            self._log_call(project_id, agent, tokens, int((time.monotonic() - started) * 1000))
            return result
        raise LLMUnavailableError(
            f"The language model is not available after {self.max_retries} retries: {type(last_error).__name__}"
        ) from last_error

    def complete(
        self,
        prompt: str,
        *,
        agent: str,
        project_id: uuid.UUID,
        key: str,
        temperature: float = 0.0,
    ) -> str:
        """Send one prompt and return the text answer.

        `key` names the call (e.g. "requirements.reference"); fake mode uses it to find the recording.
        """
        self.check_budget(project_id)
        return self._with_retries(
            project_id, agent, lambda: self.provider.complete(prompt, key=key, temperature=temperature)
        )

    def embed(self, texts: list[str], *, agent: str, project_id: uuid.UUID) -> list[list[float]]:
        """Embedding vectors for `texts` (used by same_meaning). Logged like a completion."""
        if not texts:
            return []
        self.check_budget(project_id)

        def call():
            return self.provider.embed(texts), estimate_tokens(*texts)

        return self._with_retries(project_id, agent, call)
