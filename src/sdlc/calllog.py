"""SQLite log of every run and every model, agent and test call."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    task TEXT NOT NULL,
    started_at REAL NOT NULL,
    finished_at REAL,
    outcome TEXT,
    handled_by TEXT
);
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES runs(id),
    ts REAL NOT NULL,
    stage TEXT NOT NULL,
    kind TEXT NOT NULL,
    model TEXT,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    cost_usd REAL,
    duration_s REAL,
    ok INTEGER NOT NULL
);
"""


@dataclass
class Summary:
    runs: int
    passed: int
    handled_locally: int
    total_cost_usd: float


class CallLog:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.executescript(_SCHEMA)

    def start_run(self, task: str) -> int:
        cur = self.db.execute("INSERT INTO runs (task, started_at) VALUES (?, ?)", (task, time.time()))
        self.db.commit()
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, outcome: str, handled_by: str | None) -> None:
        self.db.execute(
            "UPDATE runs SET finished_at = ?, outcome = ?, handled_by = ? WHERE id = ?",
            (time.time(), outcome, handled_by, run_id),
        )
        self.db.commit()

    def record(
        self,
        run_id: int,
        *,
        stage: str,
        kind: str,
        ok: bool,
        model: str | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        cost_usd: float | None = None,
        duration_s: float | None = None,
    ) -> None:
        self.db.execute(
            "INSERT INTO calls (run_id, ts, stage, kind, model, prompt_tokens, completion_tokens,"
            " cost_usd, duration_s, ok) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, time.time(), stage, kind, model, prompt_tokens, completion_tokens,
             cost_usd, duration_s, int(ok)),
        )
        self.db.commit()

    def run_cost(self, run_id: int) -> float:
        (cost,) = self.db.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM calls WHERE run_id = ?", (run_id,)
        ).fetchone()
        return float(cost)

    def summary(self) -> Summary:
        runs, passed, local = self.db.execute(
            "SELECT COUNT(*), SUM(outcome = 'passed'), SUM(handled_by = 'local') FROM runs"
            " WHERE outcome IS NULL OR outcome != 'spec'"
        ).fetchone()
        (cost,) = self.db.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM calls").fetchone()
        return Summary(runs or 0, passed or 0, local or 0, float(cost))
