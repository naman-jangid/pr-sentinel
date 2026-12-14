"""Application configuration, loaded from environment variables (and `.env` for local use)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_IP_HASH_SALT = "dev-only-insecure-salt"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["local", "test", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"

    database_url: str = "postgresql+asyncpg://prsentinel:prsentinel@localhost:5433/prsentinel"

    # Optional integrations. Empty strings are treated as "not configured".
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None
    llm_input_budget_tokens: int = Field(default=32_000, ge=2_000, le=200_000)
    llm_max_output_tokens: int = Field(default=4_096, ge=512, le=32_000)
    llm_timeout_s: float = Field(default=180.0, ge=5, le=600)  # one HTTP call
    # The whole AI step (call + schema retry + backoffs). Keeps the analysis inside its 600 s limit,
    # so a slow model can only fail the AI step, never the deterministic verdict.
    llm_total_budget_s: float = Field(default=300.0, ge=1, le=400)
    github_token: SecretStr | None = None

    ip_hash_salt: SecretStr = SecretStr(DEV_IP_HASH_SALT)

    # Repo-root fixtures/scenarios on the host; mounted read-only at /fixtures/scenarios in compose.
    fixtures_root: Path = Path(__file__).resolve().parents[3] / "fixtures" / "scenarios"
    workspace_root: Path = Path("/tmp/pr-sentinel/workspaces")  # noqa: S108 - per-analysis 0700 subdirs
    semgrep_rules_dir: Path | None = None  # vendored community rules (set in the container image)
    max_concurrent_analyses: int = Field(default=2, ge=1, le=16)
    max_queued_analyses: int = Field(default=20, ge=0, le=500)
    rate_limit_per_hour: int = Field(default=30, ge=1)
    enable_analysis_listing: bool | None = None

    max_repo_size_mb: int = Field(default=300, ge=1)
    max_changed_files: int = Field(default=300, ge=1)
    max_diff_bytes: int = Field(default=2_000_000, ge=1)
    max_graph_files: int = Field(default=5_000, ge=1)

    @field_validator("gemini_api_key", "github_token", "gemini_model", mode="before")
    @classmethod
    def _empty_to_none(cls, value: object) -> object:
        # "KEY=   # comment" in an env file reaches us as "# comment" via Docker Compose.
        if isinstance(value, str) and (not value.strip() or value.strip().startswith("#")):
            return None
        return value

    @model_validator(mode="after")
    def _production_requirements(self) -> Settings:
        if (
            self.app_env == "production"
            and self.ip_hash_salt.get_secret_value() == DEV_IP_HASH_SALT
        ):
            raise ValueError("IP_HASH_SALT must be set to a random value in production")
        return self

    @property
    def analysis_listing_enabled(self) -> bool:
        if self.enable_analysis_listing is not None:
            return self.enable_analysis_listing
        return self.app_env == "local"

    @property
    def gemini_configured(self) -> bool:
        return self.gemini_api_key is not None and self.gemini_model is not None

    def integrations_summary(self) -> dict[str, bool]:
        """Which optional integrations are configured — booleans only, never values."""
        return {
            "gemini": self.gemini_configured,
            "github_token": self.github_token is not None,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
