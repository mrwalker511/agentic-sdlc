"""Run a coding agent (Pi by default) headless inside a worktree."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass
class AgentResult:
    ok: bool
    output: str
    duration_s: float


class AgentExecutor:
    def __init__(self, command: list[str], timeout_s: int = 1200):
        if not any("{prompt}" in part for part in command):
            raise ValueError("executor command needs a {prompt} placeholder")
        self.command = command
        self.timeout_s = timeout_s

    def build_command(self, model: str, prompt: str) -> list[str]:
        return [part.replace("{model}", model).replace("{prompt}", prompt) for part in self.command]

    def run(self, workdir: Path, model: str, prompt: str) -> AgentResult:
        started = time.monotonic()
        try:
            proc = subprocess.run(
                self.build_command(model, prompt),
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=self.timeout_s,
            )
        except subprocess.TimeoutExpired as exc:
            return AgentResult(False, f"agent timed out after {self.timeout_s}s\n{exc.stdout or ''}",
                               time.monotonic() - started)
        except FileNotFoundError as exc:
            return AgentResult(False, f"agent command not found: {exc}", time.monotonic() - started)
        output = (proc.stdout or "") + (proc.stderr or "")
        return AgentResult(proc.returncode == 0, output, time.monotonic() - started)
