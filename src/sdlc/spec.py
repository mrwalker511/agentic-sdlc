"""Spec stage: turn a rough idea into a spec, task files and acceptance tests.

Layout written under OUT/<slug>/:
  spec.md          summary, acceptance criteria and the task list
  tasks/NN-*.md    one task file per task, ready for `sdlc run` or `sdlc eval`
Acceptance tests are written into the target repo at the paths the tasks name, and existing
files are never overwritten.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

from . import privacy

_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.DOTALL)
_CONTEXT_FILE_LIMIT = 300

SPEC_SYSTEM = """You are the spec writer in a software delivery pipeline. Turn the idea into a short
spec and a list of small tasks a coding agent can finish one at a time.

Rules:
- Each task changes one or two files and has one acceptance test file that fails until the task is done.
- Write the acceptance test code in full. Tests check behaviour, not implementation details.
- The test command runs only that task's test file, for example: python -m pytest -q tests/test_x.py
- Order tasks so each one builds on the ones before it.
- Use paths that fit the repository files listed, and relative paths only.

Reply with JSON only, in this shape:
{"title": "...", "summary": "two or three sentences",
 "acceptance_criteria": ["one sentence each"],
 "tasks": [{"title": "...", "goal": "what to build, in plain words",
            "files": ["src/..."], "test": "python -m pytest -q tests/test_x.py",
            "test_file": "tests/test_x.py", "test_code": "full test file contents"}]}"""


class SpecTask(BaseModel):
    title: str = Field(min_length=3)
    goal: str = Field(min_length=10)
    files: list[str] = Field(min_length=1)
    test: str
    test_file: str
    test_code: str = Field(min_length=20)

    @field_validator("files", "test_file")
    @classmethod
    def _relative_paths(cls, value):
        paths = value if isinstance(value, list) else [value]
        for path in paths:
            pure = PurePosixPath(path)
            if pure.is_absolute() or ".." in pure.parts or "\\" in path:
                raise ValueError(f"path must be relative and stay inside the repo: {path}")
        return value


class SpecDraft(BaseModel):
    title: str = Field(min_length=3)
    summary: str
    acceptance_criteria: list[str] = Field(min_length=1)
    tasks: list[SpecTask] = Field(min_length=1)


class SpecError(ValueError):
    pass


@dataclass
class Idea:
    title: str | None
    body: str
    private: bool = False


def parse_idea(text: str) -> Idea:
    match = _FRONT_MATTER.match(text)
    meta, body = ({}, text)
    if match:
        meta = yaml.safe_load(match.group(1)) or {}
        body = match.group(2)
        if not isinstance(meta, dict):
            raise SpecError("idea front matter must be a YAML mapping")
    body = body.strip()
    if len(body) < 20:
        raise SpecError("the idea needs at least a sentence or two of description")
    return Idea(meta.get("title"), body, bool(meta.get("private", False)))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48] or "spec"


def repo_context(repo: Path) -> str:
    """List tracked files so the model picks paths that fit the repo."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return "(no git file list available)"
    files = out.splitlines()
    shown = "\n".join(files[:_CONTEXT_FILE_LIMIT])
    extra = len(files) - _CONTEXT_FILE_LIMIT
    return shown + (f"\n... and {extra} more files" if extra > 0 else "")


def user_prompt(idea: Idea, context: str, max_tasks: int) -> str:
    title = f"Working title: {idea.title}\n\n" if idea.title else ""
    return (f"{title}## Idea\n\n{idea.body}\n\n## Repository files\n\n{context}\n\n"
            f"Write at most {max_tasks} tasks.")


def parse_draft(text: str, allowed_prefixes: list[str], max_tasks: int) -> SpecDraft:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        draft = SpecDraft.model_validate(json.loads(cleaned))
    except json.JSONDecodeError as exc:
        raise SpecError(f"reply was not valid JSON: {exc}") from exc
    except ValidationError as exc:
        raise SpecError(f"reply did not match the spec shape: {exc.errors()[0]['msg']}") from exc
    problems = []
    if len(draft.tasks) > max_tasks:
        problems.append(f"{len(draft.tasks)} tasks is more than the limit of {max_tasks}")
    titles = [t.title.lower() for t in draft.tasks]
    if len(set(titles)) != len(titles):
        problems.append("task titles must be unique")
    for task in draft.tasks:
        if not any(task.test.strip().startswith(p) for p in allowed_prefixes):
            problems.append(f"test command for '{task.title}' must start with one of: "
                            + ", ".join(allowed_prefixes))
        if task.test_file not in task.test:
            problems.append(f"test command for '{task.title}' must run its test file {task.test_file}")
        if any(c in task.test for c in ";&|`$<>\n"):
            problems.append(f"test command for '{task.title}' may not chain or redirect commands")
    if problems:
        raise SpecError("; ".join(problems))
    return draft


@dataclass
class SpecResult:
    draft: SpecDraft
    spec_dir: Path
    task_files: list[Path] = field(default_factory=list)
    tests_written: list[Path] = field(default_factory=list)
    tests_skipped: list[Path] = field(default_factory=list)
    model: str = ""
    redactions: int = 0


def render_spec(draft: SpecDraft) -> str:
    lines = [f"# {draft.title}", "", draft.summary, "", "## Acceptance criteria", ""]
    lines += [f"- {c}" for c in draft.acceptance_criteria]
    lines += ["", "## Tasks", ""]
    lines += [f"{i}. {t.title} (`{t.test}`)" for i, t in enumerate(draft.tasks, 1)]
    return "\n".join(lines) + "\n"


def render_task(task: SpecTask, private: bool) -> str:
    meta = {"title": task.title, "files": task.files + [task.test_file], "test": task.test}
    if private:
        meta["private"] = True
    front = yaml.safe_dump(meta, sort_keys=False).strip()
    goal = f"{task.goal}\n\nMake `{task.test_file}` pass without editing it."
    return f"---\n{front}\n---\n{goal}\n"


def write_spec(draft: SpecDraft, out_dir: Path, repo: Path, *, private: bool, write_tests: bool) -> SpecResult:
    spec_dir = out_dir / slugify(draft.title)
    if spec_dir.exists():
        raise SpecError(f"{spec_dir} already exists; move it or pick another --out")
    (spec_dir / "tasks").mkdir(parents=True)
    result = SpecResult(draft, spec_dir)
    (spec_dir / "spec.md").write_text(render_spec(draft))
    for i, task in enumerate(draft.tasks, 1):
        path = spec_dir / "tasks" / f"{i:02d}-{slugify(task.title)}.md"
        path.write_text(render_task(task, private))
        result.task_files.append(path)
        if write_tests:
            test_path = repo / task.test_file
            if test_path.exists():
                result.tests_skipped.append(test_path)
            else:
                test_path.parent.mkdir(parents=True, exist_ok=True)
                test_path.write_text(task.test_code.rstrip() + "\n")
                result.tests_written.append(test_path)
    return result


def draft_spec(gateway, log, settings, idea: Idea, context: str) -> tuple[SpecDraft, str, int]:
    """Ask the spec model for a draft, with one repair attempt. Returns draft, model and redactions.

    `gateway` is any object with `chat(model, system, user)`; `log` is a CallLog.
    """
    cfg = settings.spec
    model = settings.models.local_code if idea.private else cfg.model
    prompt = user_prompt(idea, context, cfg.max_tasks)
    redactions = 0
    if model not in settings.privacy.local_models and settings.privacy.redact_secrets:
        prompt, redactions = privacy.redact(prompt)

    run_id = log.start_run(f"spec: {idea.title or idea.body[:40]}")
    outcome = "spec"
    try:
        reply = gateway.chat(model, SPEC_SYSTEM, prompt)
        log.record(run_id, stage="spec", kind="chat", model=model, ok=True,
                   prompt_tokens=reply.prompt_tokens, completion_tokens=reply.completion_tokens,
                   cost_usd=reply.cost_usd, duration_s=reply.duration_s)
        try:
            draft = parse_draft(reply.content, cfg.allowed_test_prefixes, cfg.max_tasks)
        except SpecError as first_error:
            repair = (f"{prompt}\n\n## Your last reply was rejected\n\n{first_error}\n\n"
                      "Reply again with corrected JSON only.")
            reply = gateway.chat(model, SPEC_SYSTEM, repair)
            log.record(run_id, stage="spec-repair", kind="chat", model=model, ok=True,
                       prompt_tokens=reply.prompt_tokens, completion_tokens=reply.completion_tokens,
                       cost_usd=reply.cost_usd, duration_s=reply.duration_s)
            draft = parse_draft(reply.content, cfg.allowed_test_prefixes, cfg.max_tasks)
        return draft, model, redactions
    finally:
        log.finish_run(run_id, outcome, None)
