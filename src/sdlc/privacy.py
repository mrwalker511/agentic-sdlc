"""Privacy gate: keep private work local and scrub secrets from anything sent to a frontier model."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

# Each pattern names a kind of secret. They aim at well-known token shapes, so a match is very
# likely real; the generic assignment pattern catches `password = "..."` style lines.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai-key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("assignment", re.compile(
        r"(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\b(\s*[:=]\s*)"
        r"(['\"]?)([^\s'\"]{8,})\3")),
]


@dataclass(frozen=True)
class Finding:
    kind: str
    line: int


def scan(text: str) -> list[Finding]:
    """Return every secret-shaped match with its line number. Never returns the secret itself."""
    findings = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            findings.append(Finding(kind, text.count("\n", 0, match.start()) + 1))
    return sorted(findings, key=lambda f: (f.line, f.kind))


def redact(text: str) -> tuple[str, int]:
    """Replace secrets with [REDACTED:kind] markers. Returns the new text and how many were replaced."""
    count = 0

    def _sub(kind: str):
        def inner(match: re.Match[str]) -> str:
            nonlocal count
            count += 1
            if kind == "assignment":
                return f"{match.group(1)}{match.group(2)}[REDACTED:{kind}]"
            return f"[REDACTED:{kind}]"
        return inner

    for kind, pattern in _PATTERNS:
        text = pattern.sub(_sub(kind), text)
    return text, count


def matches_private_path(files: list[str], private_paths: list[str]) -> str | None:
    """Return the first file that matches a private glob, or None."""
    for file in files:
        normalized = file.replace("\\", "/")
        while normalized.startswith("./"):
            normalized = normalized[2:]
        for pattern in private_paths:
            candidates = [pattern] + ([pattern[3:]] if pattern.startswith("**/") else [])
            if any(fnmatch.fnmatch(normalized, c) for c in candidates):
                return file
    return None


def scan_files(root: Path, files: list[str]) -> dict[str, list[Finding]]:
    """Scan the task's files that exist under root. Missing files are skipped."""
    found: dict[str, list[Finding]] = {}
    for file in files:
        path = root / file
        if path.is_file():
            try:
                hits = scan(path.read_text(errors="ignore"))
            except OSError:
                continue
            if hits:
                found[file] = hits
    return found
