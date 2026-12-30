"""Scorecards for running a fixed set of tasks, so route and model changes can be compared."""

from __future__ import annotations

from dataclasses import dataclass

from .orchestrator import RunResult


@dataclass
class EvalRow:
    title: str
    passed: bool
    lane: str | None
    attempts: int
    kept_local: bool
    duration_s: float
    cost_usd: float

    @classmethod
    def from_result(cls, result: RunResult, duration_s: float, cost_usd: float) -> "EvalRow":
        return cls(result.task.title, result.outcome == "passed", result.handled_by,
                   len(result.attempts), result.kept_local_reason is not None, duration_s, cost_usd)


def scorecard(rows: list[EvalRow]) -> str:
    passed = [r for r in rows if r.passed]
    local = [r for r in passed if r.lane == "local"]
    total_cost = sum(r.cost_usd for r in rows)
    lines = [
        "# Eval scorecard",
        "",
        f"Passed {len(passed)} of {len(rows)} tasks. "
        f"{len(local)} of the passes stayed on the local lane. Logged frontier cost ${total_cost:.4f}.",
        "",
        "| Task | Result | Lane | Attempts | Time (s) | Cost (USD) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lane = (r.lane or "none") + (" (kept local)" if r.kept_local else "")
        lines.append(f"| {r.title} | {'pass' if r.passed else 'fail'} | {lane} | {r.attempts} | "
                     f"{r.duration_s:.0f} | {r.cost_usd:.4f} |")
    return "\n".join(lines) + "\n"
