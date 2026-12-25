"""Parse task.md files: YAML front matter plus a Markdown goal."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)


class Task(BaseModel):
    title: str
    goal: str
    test: str = Field(description="Shell command that passes only when the task is done")
    files: list[str] = []
    private: bool = Field(default=False, description="Keep every model call on the local lane")

    @property
    def slug(self) -> str:
        slug = re.sub(r"[^a-z0-9]+", "-", self.title.lower()).strip("-")
        return slug[:48] or "task"


class TaskFormatError(ValueError):
    pass


def parse_task(text: str) -> Task:
    match = _FRONT_MATTER.match(text)
    if not match:
        raise TaskFormatError("task file must start with YAML front matter between --- lines")
    meta = yaml.safe_load(match.group(1)) or {}
    if not isinstance(meta, dict):
        raise TaskFormatError("front matter must be a YAML mapping")
    goal = match.group(2).strip()
    if not goal:
        raise TaskFormatError("task file needs a goal below the front matter")
    missing = [key for key in ("title", "test") if not meta.get(key)]
    if missing:
        raise TaskFormatError(f"front matter is missing: {', '.join(missing)}")
    return Task(goal=goal, **meta)


def load_task(path: Path) -> Task:
    return parse_task(path.read_text())
