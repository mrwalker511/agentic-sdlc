"""Run the task's test command and report pass or fail."""

from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

_TAIL_CHARS = 4000


@dataclass
class VerifyResult:
    passed: bool
    output_tail: str
    duration_s: float


class Verifier:
    def __init__(self, timeout_s: int = 600):
        self.timeout_s = timeout_s

    def run(self, workdir: Path, command: str) -> VerifyResult:
        started = time.monotonic()
        try:
            # The command comes from the task file the user wrote, so a shell is expected here.
            proc = subprocess.run(command, shell=True, cwd=workdir, capture_output=True,
                                  text=True, timeout=self.timeout_s)
        except subprocess.TimeoutExpired:
            return VerifyResult(False, f"tests timed out after {self.timeout_s}s",
                                time.monotonic() - started)
        output = (proc.stdout or "") + (proc.stderr or "")
        return VerifyResult(proc.returncode == 0, output[-_TAIL_CHARS:], time.monotonic() - started)
