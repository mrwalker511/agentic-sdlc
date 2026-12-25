"""Git worktree helpers: each task runs on its own branch in its own folder."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@dataclass
class Worktree:
    repo: Path
    path: Path
    branch: str
    base_sha: str

    @classmethod
    def create(cls, repo: Path, root: Path, branch: str) -> "Worktree":
        base_sha = _git(repo, "rev-parse", "HEAD")
        path = (root / branch.replace("/", "-")).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        _git(repo, "worktree", "add", "-b", branch, str(path), base_sha)
        return cls(repo, path, branch, base_sha)

    def commit_all(self, message: str) -> bool:
        """Commit any uncommitted changes. Returns True when a commit was made."""
        _git(self.path, "add", "-A")
        if not _git(self.path, "status", "--porcelain"):
            return False
        _git(self.path, "commit", "-q", "-m", message)
        return True

    def diff(self) -> str:
        return _git(self.path, "diff", f"{self.base_sha}..HEAD")

    def has_changes(self) -> bool:
        return bool(_git(self.path, "rev-list", f"{self.base_sha}..HEAD"))

    def remove(self) -> None:
        _git(self.repo, "worktree", "remove", "--force", str(self.path))
