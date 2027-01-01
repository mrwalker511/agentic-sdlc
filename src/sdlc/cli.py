"""Command line: `sdlc run TASK.md` and `sdlc report`."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from .calllog import CallLog
from .config import Settings, load_settings
from .evaluate import EvalRow, scorecard
from .doctor import check_gateway, check_litellm_config, check_tools, format_checks, ping_models
from .executor import AgentExecutor
from .gateway import Gateway
from .orchestrator import Orchestrator, RunResult
from .spec import SpecError, draft_spec, parse_idea, repo_context, write_spec
from .task import Task, TaskFormatError, load_task
from .verify import Verifier
from .worktree import Worktree


def _publish(result: RunResult, worktree: Worktree, report_path: Path) -> None:
    """Push the branch and open a draft pull request with the GitHub CLI."""
    subprocess.run(["git", "push", "-u", "origin", worktree.branch], cwd=worktree.path, check=True)
    subprocess.run(["gh", "pr", "create", "--draft", "--title", result.task.title,
                    "--body-file", str(report_path), "--head", worktree.branch],
                   cwd=worktree.path, check=True)


def build_orchestrator(settings: Settings, log: CallLog) -> Orchestrator:
    return Orchestrator(
        settings,
        Gateway.from_env(settings.gateway.base_url, settings.gateway.api_key_env),
        AgentExecutor(settings.executor.command, settings.executor.timeout_s),
        Verifier(settings.verify.timeout_s),
        log,
    )


def run_task(orchestrator: Orchestrator, settings: Settings, repo: Path, task: Task
             ) -> tuple[RunResult, Worktree, Path]:
    """Run one task in a fresh worktree and write its report. Returns the result, worktree and report."""
    branch = f"sdlc/{task.slug}-{time.strftime('%Y%m%d-%H%M%S')}"
    worktree = Worktree.create(repo, repo / settings.worktree_dir, branch)
    result = orchestrator.run(task, worktree)
    reports = repo / ".sdlc" / "runs"
    reports.mkdir(parents=True, exist_ok=True)
    report_path = reports / f"{result.run_id}-{task.slug}.md"
    report_path.write_text(result.report_markdown())
    return result, worktree, report_path


def _settings_for(args: argparse.Namespace, repo: Path) -> Settings:
    return load_settings(Path(args.config) if args.config else repo / "config" / "sdlc.yaml")


def cmd_run(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    settings = _settings_for(args, repo)
    try:
        task = load_task(Path(args.task))
    except (OSError, TaskFormatError) as exc:
        print(f"Could not read the task file: {exc}", file=sys.stderr)
        return 2

    log = CallLog(repo / settings.log_db)
    result, worktree, report_path = run_task(build_orchestrator(settings, log), settings, repo, task)
    print(result.report_markdown())
    print(f"Branch: {worktree.branch}\nWorktree: {worktree.path}\nReport: {report_path}")

    if result.outcome == "passed" and args.open_pr:
        _publish(result, worktree, report_path)
    return 0 if result.outcome == "passed" else 1


def cmd_eval(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    settings = _settings_for(args, repo)
    task_files = sorted(Path(args.tasks).glob("*.md"))
    if not task_files:
        print(f"No task files in {args.tasks}", file=sys.stderr)
        return 2
    try:
        tasks = [load_task(path) for path in task_files]
    except TaskFormatError as exc:
        print(f"Could not read a task file: {exc}", file=sys.stderr)
        return 2

    log = CallLog(repo / settings.log_db)
    orchestrator = build_orchestrator(settings, log)
    rows: list[EvalRow] = []
    for task in tasks:
        print(f"Running: {task.title}", flush=True)
        started = time.monotonic()
        result, _, _ = run_task(orchestrator, settings, repo, task)
        rows.append(EvalRow.from_result(result, time.monotonic() - started, log.run_cost(result.run_id)))

    card = scorecard(rows)
    out_dir = repo / ".sdlc" / "evals"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.md"
    out_path.write_text(card)
    print(card)
    print(f"Scorecard: {out_path}")
    return 0 if all(r.passed for r in rows) else 1


def cmd_spec(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    settings = _settings_for(args, repo)
    try:
        idea = parse_idea(Path(args.idea).read_text())
    except (OSError, SpecError) as exc:
        print(f"Could not read the idea file: {exc}", file=sys.stderr)
        return 2
    if args.local:
        idea.private = True

    log = CallLog(repo / settings.log_db)
    gateway = Gateway.from_env(settings.gateway.base_url, settings.gateway.api_key_env)
    try:
        draft, model, redactions = draft_spec(gateway, log, settings, idea, repo_context(repo))
        result = write_spec(draft, Path(args.out).resolve(), repo, private=idea.private,
                            write_tests=not args.no_tests)
    except SpecError as exc:
        print(f"The spec could not be written: {exc}", file=sys.stderr)
        return 1
    except httpx.HTTPError as exc:
        print(f"The spec model could not be reached: {exc}. Is LiteLLM running? Try sdlc doctor.",
              file=sys.stderr)
        return 1

    print(f"Spec: {result.spec_dir / 'spec.md'} (written by {model})")
    if redactions:
        print(f"Secrets redacted before the model saw the idea: {redactions}")
    print(f"Tasks ({len(result.task_files)}):")
    for path in result.task_files:
        print(f"  {path}")
    for path in result.tests_written:
        print(f"  wrote test {path}")
    for path in result.tests_skipped:
        print(f"  kept existing {path}; read it to check it still fits the task")
    if result.tests_written:
        print("Read the new tests, commit them, then run:")
    else:
        print("Next:")
    print(f"  sdlc eval {result.spec_dir / 'tasks'} --repo {repo}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    settings = load_settings(repo / "config" / "sdlc.yaml")
    s = CallLog(repo / settings.log_db).summary()
    local_share = f"{100 * s.handled_locally / s.passed:.0f}%" if s.passed else "n/a"
    print(f"Runs: {s.runs}\nPassed: {s.passed}\nPassed on the local lane: {local_share}\n"
          f"Logged frontier cost: ${s.total_cost_usd:.4f}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    config_path = Path(args.config) if args.config else repo / "config" / "sdlc.yaml"
    settings = load_settings(config_path)
    api_key_env = settings.gateway.api_key_env
    api_key = os.environ.get(api_key_env) if api_key_env else None
    checks = check_tools(settings, need_gh=args.pr)
    litellm_path = Path(args.litellm_config) if args.litellm_config else repo / "config" / "litellm.yaml"
    checks.append(check_litellm_config(litellm_path))
    with httpx.Client() as client:
        checks += check_gateway(settings, client, api_key)
        if args.ping and all(c.ok for c in checks if c.name.startswith("gateway")):
            checks += ping_models(settings, client, api_key)
    print(format_checks(checks))
    failed = [c for c in checks if not c.ok]
    print(f"\n{len(checks) - len(failed)} of {len(checks)} checks passed.")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sdlc")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="take one task file to a verified branch")
    run.add_argument("task", help="path to a task.md file")
    run.add_argument("--repo", default=".", help="repository to work in (default: current folder)")
    run.add_argument("--config", help="settings file (default: REPO/config/sdlc.yaml)")
    run.add_argument("--open-pr", action="store_true", help="push and open a draft pull request")
    run.set_defaults(func=cmd_run)

    spec = sub.add_parser("spec", help="turn an idea into a spec, task files and acceptance tests")
    spec.add_argument("idea", help="path to an idea .md file")
    spec.add_argument("--repo", default=".", help="repository the tasks are for (default: current folder)")
    spec.add_argument("--out", default="specs", help="folder for the spec (default: specs)")
    spec.add_argument("--config", help="settings file (default: REPO/config/sdlc.yaml)")
    spec.add_argument("--no-tests", action="store_true", help="write task files only, no test files")
    spec.add_argument("--local", action="store_true", help="keep the idea on the local model")
    spec.set_defaults(func=cmd_spec)

    evaluate = sub.add_parser("eval", help="run every task in a folder and print a scorecard")
    evaluate.add_argument("tasks", help="folder of task .md files")
    evaluate.add_argument("--repo", default=".", help="repository to work in (default: current folder)")
    evaluate.add_argument("--config", help="settings file (default: REPO/config/sdlc.yaml)")
    evaluate.set_defaults(func=cmd_eval)

    report = sub.add_parser("report", help="summarize logged runs and cost")
    report.add_argument("--repo", default=".")
    report.set_defaults(func=cmd_report)

    doctor = sub.add_parser("doctor", help="check tools, gateway and models before a real run")
    doctor.add_argument("--repo", default=".", help="folder holding config/ (default: current folder)")
    doctor.add_argument("--config", help="settings file (default: REPO/config/sdlc.yaml)")
    doctor.add_argument("--litellm-config", help="LiteLLM config (default: REPO/config/litellm.yaml)")
    doctor.add_argument("--ping", action="store_true", help="also send a tiny request to each model")
    doctor.add_argument("--pr", action="store_true", help="also check for the GitHub CLI")
    doctor.set_defaults(func=cmd_doctor)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
