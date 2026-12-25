"""Prompt text for each stage. Kept short so small local models have room for the task."""

from __future__ import annotations

from .task import Task

PLAN_SYSTEM = (
    "You are the planner in a software delivery pipeline. Write a short, concrete plan a coding "
    "agent can follow: the files to change, the steps in order, and how the test command proves "
    "the work is done. Use a numbered list. Do not write the code."
)

REVIEW_SYSTEM = (
    "You are the code reviewer in a software delivery pipeline. The tests already pass. Look for "
    "logic errors, security problems, missed requirements and poor design. Reply with JSON only: "
    '{"verdict": "approve" or "changes", "summary": "one or two sentences", '
    '"issues": ["each issue as one sentence"]}'
)


def task_block(task: Task) -> str:
    files = "\n".join(f"- {f}" for f in task.files) or "- (not specified)"
    return f"# {task.title}\n\n{task.goal}\n\nFiles in scope:\n{files}\n\nTest command: `{task.test}`"


def plan_prompt(task: Task) -> str:
    return task_block(task)


def agent_prompt(task: Task, plan: str, last_failure: str | None) -> str:
    parts = [
        task_block(task),
        f"## Plan\n\n{plan}",
        "Make the change in this repository. Run the test command yourself before you finish.",
    ]
    if last_failure:
        parts.append(f"## The last attempt failed the tests\n\n```\n{last_failure}\n```\nFix the cause.")
    return "\n\n".join(parts)


def review_prompt(task: Task, diff: str) -> str:
    return f"{task_block(task)}\n\n## Diff\n\n```diff\n{diff}\n```"
