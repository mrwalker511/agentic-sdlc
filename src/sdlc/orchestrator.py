"""The milestone 1 loop: plan, try locally, escalate on failure, verify, review."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ValidationError

from . import privacy, prompts
from .calllog import CallLog
from .config import Settings
from .executor import AgentResult
from .gateway import ChatResult
from .task import Task
from .verify import VerifyResult


class ChatClient(Protocol):
    def chat(self, model: str, system: str, user: str) -> ChatResult: ...


class Agent(Protocol):
    def run(self, workdir: Path, model: str, prompt: str) -> AgentResult: ...


class Checker(Protocol):
    def run(self, workdir: Path, command: str) -> VerifyResult: ...


class Workspace(Protocol):
    path: Path
    branch: str

    def commit_all(self, message: str) -> bool: ...
    def diff(self) -> str: ...


class Review(BaseModel):
    verdict: str
    summary: str
    issues: list[str] = []


@dataclass
class Attempt:
    lane: str
    model: str
    passed: bool
    agent_ok: bool


@dataclass
class RunResult:
    run_id: int
    task: Task
    branch: str
    plan: str
    outcome: str  # "passed" or "failed"
    handled_by: str | None  # "local", "frontier" or None
    attempts: list[Attempt] = field(default_factory=list)
    review: Review | None = None
    last_failure: str | None = None
    kept_local_reason: str | None = None
    redactions: int = 0

    def report_markdown(self) -> str:
        lines = [f"# {self.task.title}", "", f"Outcome: **{self.outcome}**"]
        if self.handled_by:
            lines.append(f"Handled by the {self.handled_by} lane.")
        if self.kept_local_reason:
            lines.append(f"Kept on the local lane: {self.kept_local_reason}.")
        if self.redactions:
            lines.append(f"Secrets redacted before frontier calls: {self.redactions}.")
        lines += ["", "## Plan", "", self.plan, "", "## Attempts", ""]
        for i, a in enumerate(self.attempts, 1):
            lines.append(f"{i}. {a.lane} ({a.model}): {'tests passed' if a.passed else 'tests failed'}")
        if self.review:
            lines += ["", "## Review", "", f"Verdict: {self.review.verdict}. {self.review.summary}"]
            lines += [f"- {issue}" for issue in self.review.issues]
        if self.outcome != "passed" and self.last_failure:
            lines += ["", "## Last test output", "", "```", self.last_failure, "```"]
        return "\n".join(lines) + "\n"


def parse_review(text: str) -> Review:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return Review.model_validate(json.loads(cleaned))
    except (json.JSONDecodeError, ValidationError):
        return Review(verdict="changes", summary="The reviewer's reply was not valid JSON.",
                      issues=[text.strip()[:500]])


class Orchestrator:
    def __init__(self, settings: Settings, gateway: ChatClient, agent: Agent, checker: Checker,
                 log: CallLog):
        self.settings = settings
        self.gateway = gateway
        self.agent = agent
        self.checker = checker
        self.log = log

    def is_local(self, model: str) -> bool:
        return model in self.settings.privacy.local_models

    def _outbound(self, model: str, text: str, result: "RunResult | None" = None) -> str:
        """Scrub secrets from text bound for a frontier model."""
        if self.is_local(model) or not self.settings.privacy.redact_secrets:
            return text
        cleaned, count = privacy.redact(text)
        if result is not None:
            result.redactions += count
        return cleaned

    def keep_local_reason(self, task: Task, workdir: Path) -> str | None:
        """Why this task must stay on the local lane, or None if it may use frontier models."""
        cfg = self.settings.privacy
        if task.private:
            return "the task is marked private"
        hit = privacy.matches_private_path(task.files, cfg.private_paths)
        if hit:
            return f"{hit} matches a private path"
        if cfg.keep_local_on_secret:
            found = privacy.scan_files(workdir, task.files)
            if found:
                first = next(iter(found))
                return f"{first} contains a secret ({found[first][0].kind}, line {found[first][0].line})"
        return None

    def _chat(self, run_id: int, stage: str, model: str, system: str, user: str) -> ChatResult:
        started = time.monotonic()
        try:
            result = self.gateway.chat(model, system, user)
        except Exception:
            self.log.record(run_id, stage=stage, kind="chat", model=model, ok=False,
                            duration_s=time.monotonic() - started)
            raise
        self.log.record(run_id, stage=stage, kind="chat", model=model, ok=True,
                        prompt_tokens=result.prompt_tokens, completion_tokens=result.completion_tokens,
                        cost_usd=result.cost_usd, duration_s=result.duration_s)
        return result

    def lanes(self, task: Task, keep_local: bool = False) -> list[tuple[str, str, int]]:
        """Return (lane, model, tries) in order. Private tasks never leave the local lane."""
        m, a = self.settings.models, self.settings.attempts
        lanes = [("local", m.local_code, a.local)]
        if not (task.private or keep_local):
            lanes.append(("frontier", m.frontier_code, a.frontier))
        return lanes

    def run(self, task: Task, workspace: Workspace) -> RunResult:
        m = self.settings.models
        run_id = self.log.start_run(task.title)
        reason = self.keep_local_reason(task, workspace.path)
        plan_model = m.local_code if reason else m.plan
        review_model = m.local_code if reason else m.review

        result = RunResult(run_id, task, workspace.branch, "", outcome="failed", handled_by=None,
                           kept_local_reason=reason)
        result.plan = self._chat(run_id, "plan", plan_model, prompts.PLAN_SYSTEM,
                                 self._outbound(plan_model, prompts.plan_prompt(task), result)).content
        plan = result.plan

        last_failure: str | None = None
        for lane, model, tries in self.lanes(task, keep_local=reason is not None):
            for _ in range(tries):
                prompt = self._outbound(model, prompts.agent_prompt(task, plan, last_failure), result)
                agent = self.agent.run(workspace.path, model, prompt)
                self.log.record(run_id, stage="execute", kind="agent", model=model, ok=agent.ok,
                                duration_s=agent.duration_s)
                workspace.commit_all(f"{task.title} ({lane} attempt)")
                check = self.checker.run(workspace.path, task.test)
                self.log.record(run_id, stage="verify", kind="test", ok=check.passed,
                                duration_s=check.duration_s)
                result.attempts.append(Attempt(lane, model, check.passed, agent.ok))
                if check.passed:
                    result.outcome, result.handled_by = "passed", lane
                    break
                last_failure = check.output_tail or agent.output[-2000:]
            if result.outcome == "passed":
                break

        result.last_failure = last_failure
        if result.outcome == "passed":
            reply = self._chat(run_id, "review", review_model, prompts.REVIEW_SYSTEM,
                               self._outbound(review_model, prompts.review_prompt(task, workspace.diff()),
                                              result))
            result.review = parse_review(reply.content)

        self.log.finish_run(run_id, result.outcome, result.handled_by)
        return result
