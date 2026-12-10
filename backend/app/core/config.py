"""Platform settings. Values come from environment variables or the .env file.

The defaults are the SRDS values (see docs/SRDS.pdf, Sections 3.1 and 4.1).
"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "Self-Repairing Multi-Agent Code Generation"
    app_version: str = "0.1.0"

    # LLM
    llm_mode: str = "fake"  # "fake" (recorded responses, no internet) or "real" (Gemini)

    # Sandbox (FR-SB-02, NFR 4.1.4)
    sandbox_image: str = "fyp-sandbox:latest"
    sandbox_timeout_s: int = 300
    sandbox_cpus: float = 2.0
    sandbox_memory: str = "2g"
    workspaces_dir: Path = REPO_ROOT / "workspaces"


settings = Settings()
