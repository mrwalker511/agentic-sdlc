"""Check that the local setup is ready for a real run: tools, gateway and models."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx

from .config import Settings

PLACEHOLDER = "REPLACE_WITH_GEMINI_MODEL_ID"


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def check_tools(settings: Settings, need_gh: bool = False) -> list[Check]:
    tools = [("git", "install git"), (settings.executor.command[0], "install Pi, or change executor.command")]
    if need_gh:
        tools.append(("gh", "install the GitHub CLI to use --open-pr"))
    checks = []
    for tool, fix in tools:
        path = shutil.which(tool)
        checks.append(Check(f"{tool} on PATH", bool(path), path or fix))
    return checks


def check_litellm_config(path: Path) -> Check:
    if not path.exists():
        return Check("LiteLLM config", False, f"{path} not found")
    if PLACEHOLDER in path.read_text():
        return Check("LiteLLM config", False, f"set the Gemini model ID in {path}")
    return Check("LiteLLM config", True, str(path))


def _headers(api_key: str | None) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"} if api_key else {}


def check_gateway(settings: Settings, client: httpx.Client, api_key: str | None = None) -> list[Check]:
    base = settings.gateway.base_url.rstrip("/")
    try:
        response = client.get(f"{base}/models", headers=_headers(api_key), timeout=10)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        return [Check("gateway reachable", False, f"{base}: {exc}. Start LiteLLM on that address")]
    served = {item.get("id") for item in response.json().get("data", [])}
    m = settings.models
    wanted = sorted({m.plan, m.local_code, m.frontier_code, m.review})
    checks = [Check("gateway reachable", True, base)]
    for model in wanted:
        checks.append(Check(f"gateway serves {model}", model in served,
                            "listed" if model in served else "missing from config/litellm.yaml"))
    return checks


def ping_models(settings: Settings, client: httpx.Client, api_key: str | None = None) -> list[Check]:
    """Send a one-word request to each model, which proves llama-server and Vertex answer."""
    base = settings.gateway.base_url.rstrip("/")
    m = settings.models
    checks = []
    for model in sorted({m.plan, m.local_code, m.frontier_code, m.review}):
        body = {"model": model, "max_tokens": 5,
                "messages": [{"role": "user", "content": "Reply with the word OK."}]}
        try:
            response = client.post(f"{base}/chat/completions", json=body,
                                   headers=_headers(api_key), timeout=120)
            response.raise_for_status()
            checks.append(Check(f"{model} answers", True, "replied"))
        except httpx.HTTPError as exc:
            hint = "is llama-server running?" if model.startswith("local") else "check Vertex sign-in and model ID"
            checks.append(Check(f"{model} answers", False, f"{exc}; {hint}"))
    return checks


def format_checks(checks: list[Check]) -> str:
    return "\n".join(f"[{'ok' if c.ok else 'FAIL'}] {c.name}: {c.detail}" for c in checks)
