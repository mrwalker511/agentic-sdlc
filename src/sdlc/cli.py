"""Command line: `sdlc run TASK.md` and `sdlc report`."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from .calllog import CallLog
from .config import load_settings
from .executor import AgentExecutor
from .gateway import Gateway
from .orchestrator import Orchestrator, RunResult
from .task import TaskFormatError, load_task
from .verify import Verifier
from .worktree import Worktree


def _publish(result: RunResult, worktree: Worktree, report_path: Path) -> None:
    """Push the branch and open a draft pull request with the GitHub CLI."""
    subprocess.run(["git", "push", "-u", "origin", worktree.branch], cwd=worktree.path, check=True)
    subprocess.run(["gh", "pr", "create", "--draft", "--title", result.task.title,
                    "--body-file", str(report_path), "--head", worktree.branch],
                   cwd=worktree.path, check=True)


def cmd_run(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    settings = load_settings(Path(args.config) if args.config else repo / "config" / "sdlc.yaml")
    try:
        task = load_task(Path(args.task))
    except (OSError, TaskFormatError) as exc:
        print(f"Could not read the task file: {exc}", file=sys.stderr)
        return 2

    log = CallLog(repo / settings.log_db)
    orchestrator = Orchestrator(
        settings,
        Gateway.from_env(settings.gateway.base_url, settings.gateway.api_key_env),
        AgentExecutor(settings.executor.command, settings.executor.timeout_s),
        Verifier(settings.verify.timeout_s),
        log,
    )
    branch = f"sdlc/{task.slug}-{time.strftime('%Y%m%d-%H%M%S')}"
    worktree = Worktree.create(repo, repo / settings.worktree_dir, branch)
    result = orchestrator.run(task, worktree)

    reports = repo / ".sdlc" / "runs"
    reports.mkdir(parents=True, exist_ok=True)
    report_path = reports / f"{result.run_id}-{task.slug}.md"
    report_path.write_text(result.report_markdown())
    print(result.report_markdown())
    print(f"Branch: {branch}\nWorktree: {worktree.path}\nReport: {report_path}")

    if result.outcome == "passed" and args.open_pr:
        _publish(result, worktree, report_path)
    return 0 if result.outcome == "passed" else 1


def cmd_report(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    settings = load_settings(repo / "config" / "sdlc.yaml")
    s = CallLog(repo / settings.log_db).summary()
    local_share = f"{100 * s.handled_locally / s.passed:.0f}%" if s.passed else "n/a"
    print(f"Runs: {s.runs}\nPassed: {s.passed}\nPassed on the local lane: {local_share}\n"
          f"Logged frontier cost: ${s.total_cost_usd:.4f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdlc")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="take one task file to a verified branch")
    run.add_argument("task", help="path to a task.md file")
    run.add_argument("--repo", default=".", help="repository to work in (default: current folder)")
    run.add_argument("--config", help="settings file (default: REPO/config/sdlc.yaml)")
    run.add_argument("--open-pr", action="store_true", help="push and open a draft pull request")
    run.set_defaults(func=cmd_run)

    report = sub.add_parser("report", help="summarize logged runs and cost")
    report.add_argument("--repo", default=".")
    report.set_defaults(func=cmd_report)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
