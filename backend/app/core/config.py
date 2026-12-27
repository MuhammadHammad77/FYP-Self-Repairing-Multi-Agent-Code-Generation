"""Shared base – Platform configuration – owner: Muhammad Hammad – SRDS default values (Sections 3.1, 4.1)

Values come from environment variables or the .env file in the repository root.
Every default below is the SRDS value. Secrets (API key, JWT secret) are only read from
the environment and are never written to logs.
"""
from __future__ import annotations

import logging
import secrets
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"

logger = logging.getLogger("app.config")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Self-Repairing Multi-Agent Code Generation"
    app_version: str = "0.7.0"

    # Platform database (SQLite, SRDS Section 5.3)
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'platform.db').as_posix()}"

    # Orchestrator (FR-OR-01): LangGraph checkpoints are in their own file, so the platform
    # database keeps exactly the 18 tables of Figure 5.4
    checkpoint_path: str = str(BACKEND_DIR / "checkpoints.db")
    pipeline_inline: bool = False  # True only in tests: run the pipeline inside the request

    # Authentication (FR-UI-01): JWT valid for 24 hours, bcrypt hashes
    jwt_secret: SecretStr | None = None  # from .env; generated at startup if missing
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24

    # LLM: "fake" = recorded responses (no internet), "real" = Google Gemini
    llm_mode: str = "fake"
    google_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.1-flash-lite"  # chat model; it must support temperature (D33)
    embedding_model: str = "gemini-embedding-2"  # separate setting, used by same_meaning
    llm_max_retries: int = 3  # rate limit / provider errors: 3 retries, then Halted
    llm_backoff_base_s: float = 10.0  # waits 10 s, 20 s, 40 s: longer than a limit per minute
    llm_timeout_s: float = 120.0  # a call without an answer after this time counts as failed
    llm_cost_per_1k_tokens: float = 0.0  # used to fill llm_calls.cost

    # Requirements and escalation (FR-RQ-02..05)
    threshold: float = Field(0.6, ge=0, le=1)  # θ, escalation threshold
    n_samples: int = Field(5, ge=1)  # number of interpretations
    max_clarification_rounds: int = 2
    similarity_threshold: float = Field(0.92, ge=0, le=1)  # same_meaning cut-off for Gemini embeddings (D34)
    fake_similarity_threshold: float = 0.8  # the same for the word-based embeddings of fake mode

    # Repair and budget (FR-OR-04, NFR 4.1.6)
    max_repair_cycles: int = 3
    token_budget: int = 300_000
    max_request_chars: int = 5_000

    # Sandbox (FR-SB-02, NFR 4.1.4)
    sandbox_image: str = "fyp-sandbox:latest"
    sandbox_timeout_s: int = 300
    sandbox_cpus: float = 2.0
    sandbox_memory: str = "2g"
    workspaces_dir: Path = REPO_ROOT / "workspaces"


    @property
    def same_meaning_threshold(self) -> float:
        return self.fake_similarity_threshold if self.llm_mode.lower() == "fake" else self.similarity_threshold


settings = Settings()


def get_jwt_secret() -> str:
    """Return the JWT secret. If .env has none, create a random one once and warn.

    A generated secret lives only in memory, so tokens stop working when the server restarts.
    """
    if settings.jwt_secret is None or not settings.jwt_secret.get_secret_value():
        settings.jwt_secret = SecretStr(secrets.token_urlsafe(48))
        logger.warning(
            "JWT_SECRET is not set in .env. A random secret was generated for this run; "
            "users must log in again after a restart. Set JWT_SECRET in .env to keep sessions."
        )
    return settings.jwt_secret.get_secret_value()
