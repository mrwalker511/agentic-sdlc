"""The practice repo's acceptance tests must fail before the tasks and pass after them."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from sdlc.task import load_task

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "practice" / "template"
TASKS = sorted((ROOT / "practice" / "tasks").glob("*.md"))
SOLUTIONS = Path(__file__).parent / "practice_solutions"


def _pytest(cwd: Path, test_file: str) -> int:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test_file],
                          cwd=cwd, capture_output=True).returncode


def test_there_are_five_valid_tasks():
    assert len(TASKS) == 5
    for path in TASKS:
        task = load_task(path)
        assert task.test.startswith("python -m pytest")


@pytest.mark.parametrize("task_path", TASKS, ids=lambda p: p.stem)
def test_acceptance_test_fails_before_and_passes_after(task_path, tmp_path):
    task = load_task(task_path)
    repo = tmp_path / "textkit"
    shutil.copytree(TEMPLATE, repo)
    test_file = task.test.split()[-1]
    assert _pytest(repo, test_file) != 0

    module = Path(task.files[0])
    shutil.copy(SOLUTIONS / module.name, repo / module)
    assert _pytest(repo, test_file) == 0
