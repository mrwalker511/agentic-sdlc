import subprocess

from sdlc.calllog import CallLog
from sdlc.cli import run_task
from sdlc.config import Settings
from sdlc.evaluate import EvalRow, scorecard
from sdlc.orchestrator import Orchestrator
from sdlc.task import Task
from sdlc.verify import Verifier

from test_orchestrator import FakeGateway, FileWritingAgent


def test_scorecard_counts_passes_lanes_and_cost():
    rows = [
        EvalRow("A", True, "local", 1, False, 12.0, 0.002),
        EvalRow("B", True, "frontier", 3, False, 40.0, 0.05),
        EvalRow("C", False, None, 2, True, 30.0, 0.0),
    ]
    card = scorecard(rows)
    assert "Passed 2 of 3 tasks. 1 of the passes stayed on the local lane." in card
    assert "$0.0520" in card
    assert "| C | fail | none (kept local) | 2 |" in card


def test_run_task_writes_a_report_per_task(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (["init", "-q", "-b", "main"], ["config", "user.name", "t"], ["config", "user.email", "t@t"],
                 ["commit", "-q", "--allow-empty", "-m", "init"]):
        subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

    settings = Settings()
    log = CallLog(":memory:")
    orch = Orchestrator(settings, FakeGateway(), FileWritingAgent(), Verifier(30), log)
    result, worktree, report = run_task(orch, settings, repo, Task(title="Write done", goal="g",
                                                                     test="test -f done.txt"))
    row = EvalRow.from_result(result, 1.0, log.run_cost(result.run_id))
    assert row.passed and row.lane == "local"
    assert report.exists() and "Outcome: **passed**" in report.read_text()
    assert round(row.cost_usd, 4) == 0.002  # frontier plan and review, 0.001 each from FakeGateway
