"""Load orchestrator settings from config/sdlc.yaml."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class GatewayConfig(BaseModel):
    base_url: str = "http://localhost:4000/v1"
    api_key_env: str | None = "LITELLM_API_KEY"


class ModelRoles(BaseModel):
    plan: str = "frontier"
    local_code: str = "local-code"
    frontier_code: str = "frontier"
    review: str = "frontier"


class Attempts(BaseModel):
    local: int = Field(default=2, ge=0)
    frontier: int = Field(default=1, ge=0)


class ExecutorConfig(BaseModel):
    command: list[str] = ["pi", "-p", "--no-session", "--model", "litellm/{model}", "{prompt}"]
    timeout_s: int = 1200


class VerifyConfig(BaseModel):
    timeout_s: int = 600


class PrivacyConfig(BaseModel):
    local_models: list[str] = ["local-fast", "local-code"]
    redact_secrets: bool = True
    private_paths: list[str] = []
    keep_local_on_secret: bool = True


class SpecConfig(BaseModel):
    model: str = "frontier"
    max_tasks: int = Field(default=8, ge=1, le=30)
    # A generated task's test command must start with one of these, so a model can't make
    # the runner execute an arbitrary shell command.
    allowed_test_prefixes: list[str] = ["python -m pytest", "pytest", "npm test", "npx vitest",
                                        "go test", "cargo test"]


class Settings(BaseModel):
    gateway: GatewayConfig = GatewayConfig()
    models: ModelRoles = ModelRoles()
    attempts: Attempts = Attempts()
    executor: ExecutorConfig = ExecutorConfig()
    verify: VerifyConfig = VerifyConfig()
    privacy: PrivacyConfig = PrivacyConfig()
    spec: SpecConfig = SpecConfig()
    log_db: str = ".sdlc/calls.db"
    worktree_dir: str = ".sdlc/worktrees"


def load_settings(path: Path | None) -> Settings:
    """Read settings from a YAML file, falling back to defaults when it is missing."""
    if path is None or not path.exists():
        return Settings()
    data = yaml.safe_load(path.read_text()) or {}
    return Settings.model_validate(data)
