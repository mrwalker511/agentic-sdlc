"""Chat calls through the LiteLLM proxy's OpenAI-compatible endpoint."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

import httpx


@dataclass
class ChatResult:
    content: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    cost_usd: float | None
    duration_s: float


class Gateway:
    def __init__(self, base_url: str, api_key: str | None = None, timeout_s: float = 300):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_s = timeout_s

    @classmethod
    def from_env(cls, base_url: str, api_key_env: str | None) -> "Gateway":
        return cls(base_url, os.environ.get(api_key_env) if api_key_env else None)

    def chat(self, model: str, system: str, user: str) -> ChatResult:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        started = time.monotonic()
        response = httpx.post(
            f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=self.timeout_s
        )
        response.raise_for_status()
        data = response.json()
        usage = data.get("usage") or {}
        cost = response.headers.get("x-litellm-response-cost")
        return ChatResult(
            content=data["choices"][0]["message"]["content"] or "",
            model=model,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            cost_usd=float(cost) if cost else None,
            duration_s=time.monotonic() - started,
        )
