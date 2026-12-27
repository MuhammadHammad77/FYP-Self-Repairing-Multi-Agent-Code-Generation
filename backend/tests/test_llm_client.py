"""Shared base – LLM client tests – owner: Muhammad Hammad – FR-OR-06, FR-OR-07, UC-02 exception"""
import logging
import math
import socket
import sys
import types
import uuid

import pytest
from pydantic import SecretStr

from app.core import config
from app.core.db import SessionLocal
from app.models import LLMCall, Project, User
from app.services.llm_client import (
    FakeProvider,
    FakeResponseMissing,
    GeminiProvider,
    LLMClient,
    LLMConfigError,
    LLMUnavailableError,
    TokenBudgetExceeded,
    hashed_embedding,
    make_provider,
)


@pytest.fixture
def project_id():
    with SessionLocal() as db:
        user = User(name="A", email="a@example.com", password_hash="x")
        db.add(user)
        db.flush()
        p = Project(user_id=user.user_id, title="t", app_type="BOOKING", client_request="r")
        db.add(p)
        db.commit()
        return p.project_id


class FlakyProvider:
    """Fails `failures` times, then answers."""

    name = "flaky"

    def __init__(self, failures):
        self.failures = failures
        self.calls = 0

    def complete(self, prompt, *, key, temperature):
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError("429 Resource exhausted (rate limit)")
        return "ok", 10

    def embed(self, texts):
        return [[1.0] for _ in texts]


def _calls(project_id):
    with SessionLocal() as db:
        return db.query(LLMCall).filter_by(project_id=project_id).all(), db.get(Project, project_id).tokens_used


def test_fake_mode_returns_recording_and_logs_the_call(project_id):
    client = LLMClient()
    assert client.provider.name == "fake"
    text = client.complete("Say hello", agent="RequirementsAgent", project_id=project_id, key="example.hello")
    assert text == "Hello from the fake LLM."
    calls, used = _calls(project_id)
    assert len(calls) == 1
    assert calls[0].agent == "RequirementsAgent" and calls[0].tokens > 0 and calls[0].latency_ms >= 0
    assert used == calls[0].tokens


def test_fake_recording_can_be_json(project_id):
    text = LLMClient().complete("x", agent="A", project_id=project_id, key="example.json")
    assert '"R1"' in text


def test_missing_fake_recording_is_a_clear_error_and_not_retried(project_id):
    sleeps = []
    with pytest.raises(FakeResponseMissing, match="no recorded response"):
        LLMClient(sleep=sleeps.append).complete("x", agent="A", project_id=project_id, key="nope")
    assert sleeps == []


def test_rate_limit_is_retried_with_exponential_backoff(project_id):
    sleeps = []
    provider = FlakyProvider(failures=2)
    text = LLMClient(provider=provider, sleep=sleeps.append).complete("x", agent="A", project_id=project_id, key="k")
    assert text == "ok" and provider.calls == 3
    assert sleeps == [10.0, 20.0]
    calls, used = _calls(project_id)
    assert len(calls) == 3 and used == 10  # failed attempts are logged with 0 tokens


def test_three_retries_then_unavailable(project_id):
    sleeps = []
    provider = FlakyProvider(failures=99)
    with pytest.raises(LLMUnavailableError, match="after 3 retries"):
        LLMClient(provider=provider, sleep=sleeps.append).complete("x", agent="A", project_id=project_id, key="k")
    assert provider.calls == 4  # 1 try + 3 retries
    assert sleeps == [10.0, 20.0, 40.0]


def test_token_budget_stops_calls(project_id):
    with SessionLocal() as db:
        db.get(Project, project_id).tokens_used = 300_000
        db.commit()
    provider = FlakyProvider(failures=0)
    with pytest.raises(TokenBudgetExceeded, match="300000 of 300000"):
        LLMClient(provider=provider).complete("x", agent="A", project_id=project_id, key="k")
    assert provider.calls == 0


def test_unknown_project_is_rejected():
    from app.services.llm_client import LLMError

    with pytest.raises(LLMError):
        LLMClient().complete("x", agent="A", project_id=uuid.uuid4(), key="example.hello")


def test_real_mode_needs_api_key(monkeypatch):
    monkeypatch.setattr(config.settings, "google_api_key", None)
    with pytest.raises(LLMConfigError, match="GOOGLE_API_KEY"):
        make_provider("real")
    with pytest.raises(LLMConfigError, match="Unknown LLM_MODE"):
        make_provider("other")


def test_real_provider_uses_settings_without_network(monkeypatch, project_id, caplog):
    """The Gemini class is replaced by a stub, so no internet is used. Checks model names and that the key is never logged."""
    seen = {}

    class StubChat:
        def __init__(self, **kw):
            seen["chat"] = kw

        def invoke(self, prompt):
            return types.SimpleNamespace(text="real answer", content="real answer", usage_metadata={"total_tokens": 42})

    class StubEmb:
        def __init__(self, **kw):
            seen["emb"] = kw

        def embed_documents(self, texts):
            return [[0.1, 0.2] for _ in texts]

    fake_module = types.SimpleNamespace(ChatGoogleGenerativeAI=StubChat, GoogleGenerativeAIEmbeddings=StubEmb)
    monkeypatch.setitem(sys.modules, "langchain_google_genai", fake_module)
    monkeypatch.setattr(config.settings, "google_api_key", SecretStr("test-key-123"))
    monkeypatch.setattr(config.settings, "gemini_model", "chat-model-x")
    monkeypatch.setattr(config.settings, "embedding_model", "embed-model-y")

    client = LLMClient(provider=GeminiProvider())
    with caplog.at_level(logging.DEBUG):
        assert client.complete("hi", agent="A", project_id=project_id, key="k", temperature=0.8) == "real answer"
        assert client.embed(["a", "b"], agent="A", project_id=project_id) == [[0.1, 0.2], [0.1, 0.2]]
    assert seen["chat"]["model"] == "chat-model-x" and seen["chat"]["temperature"] == 0.8
    assert seen["emb"]["model"] == "embed-model-y"  # embedding model is its own setting
    assert "test-key-123" not in caplog.text
    calls, used = _calls(project_id)
    assert calls[0].tokens == 42


def test_real_calls_have_a_time_limit(monkeypatch):
    """A server on this PC accepts the connection and never answers. Without a limit the pipeline would wait forever."""
    with socket.create_server(("127.0.0.1", 0)) as silent:
        monkeypatch.setenv("GOOGLE_GEMINI_BASE_URL", f"http://127.0.0.1:{silent.getsockname()[1]}")
        monkeypatch.setattr(config.settings, "google_api_key", SecretStr("test-key-123"))
        monkeypatch.setattr(config.settings, "llm_timeout_s", 1.0)
        provider = make_provider("real")
        with pytest.raises(Exception, match="(?i)timed out|timeout"):
            provider.complete("hi", key="k", temperature=0.0)
        with pytest.raises(Exception, match="(?i)timed out|timeout"):
            provider.embed(["hi"])


def test_fake_embeddings_are_similar_for_similar_text():
    def cos(a, b):
        return sum(x * y for x, y in zip(a, b))

    a = hashed_embedding("Patients can book an appointment with a doctor")
    b = hashed_embedding("A patient books appointments with doctors")
    c = hashed_embedding("The admin exports monthly sales reports")
    assert math.isclose(cos(a, a), 1.0, rel_tol=1e-9)
    assert cos(a, b) > cos(a, c)
    assert FakeProvider().embed(["x"])[0] == hashed_embedding("x")


def test_settings_defaults_are_srds_values():
    s = config.Settings(_env_file=None)
    assert (s.threshold, s.n_samples, s.max_clarification_rounds, s.max_repair_cycles) == (0.6, 5, 2, 3)
    assert (s.sandbox_timeout_s, s.sandbox_cpus, s.sandbox_memory, s.token_budget) == (300, 2.0, "2g", 300_000)
    assert s.jwt_expire_hours == 24 and s.llm_mode == "fake" and s.llm_max_retries == 3
    assert s.embedding_model != s.gemini_model
