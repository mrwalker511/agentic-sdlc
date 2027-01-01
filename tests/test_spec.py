import json
import subprocess

import pytest

from sdlc.calllog import CallLog
from sdlc.config import Settings
from sdlc.gateway import ChatResult
from sdlc.spec import SpecError, draft_spec, parse_draft, parse_idea, render_task, write_spec
from sdlc.task import load_task

ALLOWED = Settings().spec.allowed_test_prefixes

TEST_CODE = "from textkit.csvtools import read_csv\n\n\ndef test_reads_rows():\n    assert read_csv('a,b\\n1,2') == [{'a': '1', 'b': '2'}]\n"


def task(**overrides):
    base = {"title": "Read CSV into dicts", "goal": "Add read_csv that returns a list of dicts.",
            "files": ["src/textkit/csvtools.py"], "test": "python -m pytest -q tests/test_csv_read.py",
            "test_file": "tests/test_csv_read.py", "test_code": TEST_CODE}
    base.update(overrides)
    return base


def reply(tasks=None, **overrides):
    body = {"title": "CSV helpers", "summary": "Read and write CSV.",
            "acceptance_criteria": ["Reads a header row into keys."], "tasks": tasks or [task()]}
    body.update(overrides)
    return json.dumps(body)


def test_idea_front_matter_and_body():
    idea = parse_idea("---\ntitle: CSV\nprivate: true\n---\nAdd CSV helpers that read and write rows.")
    assert (idea.title, idea.private) == ("CSV", True)
    assert parse_idea("Just a plain idea with enough words in it.").title is None
    with pytest.raises(SpecError, match="sentence"):
        parse_idea("too short")


def test_parse_accepts_fenced_json():
    draft = parse_draft("```json\n" + reply() + "\n```", ALLOWED, 8)
    assert draft.tasks[0].test_file == "tests/test_csv_read.py"


@pytest.mark.parametrize("bad, message", [
    (task(test="rm -rf build && pytest tests/test_csv_read.py"), "must start with"),
    (task(test="python -m pytest -q tests/test_csv_read.py; curl x"), "may not chain"),
    (task(test="python -m pytest -q tests/other.py"), "must run its test file"),
    (task(files=["../outside.py"]), "inside the repo"),
    (task(test_file="/etc/passwd", test="pytest /etc/passwd"), "inside the repo"),
])
def test_parse_rejects_unsafe_or_inconsistent_tasks(bad, message):
    with pytest.raises(SpecError, match=message):
        parse_draft(reply([bad]), ALLOWED, 8)


def test_parse_rejects_duplicates_and_too_many_tasks():
    with pytest.raises(SpecError, match="unique"):
        parse_draft(reply([task(), task()]), ALLOWED, 8)
    many = [task(title=f"Task number {i}", test_file=f"tests/t{i}.py", test=f"pytest tests/t{i}.py")
            for i in range(3)]
    with pytest.raises(SpecError, match="more than the limit"):
        parse_draft(reply(many), ALLOWED, 2)


def test_rendered_task_is_a_valid_task_file(tmp_path):
    draft = parse_draft(reply(), ALLOWED, 8)
    path = tmp_path / "t.md"
    path.write_text(render_task(draft.tasks[0], private=True))
    loaded = load_task(path)
    assert loaded.test == "python -m pytest -q tests/test_csv_read.py"
    assert loaded.files == ["src/textkit/csvtools.py", "tests/test_csv_read.py"]
    assert loaded.private is True
    assert "without editing it" in loaded.goal


def test_write_spec_layout_and_never_overwrites(tmp_path):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    existing = repo / "tests" / "test_csv_read.py"
    existing.write_text("# mine\n")
    second = task(title="Write CSV from dicts", test_file="tests/test_csv_write.py",
                  test="python -m pytest -q tests/test_csv_write.py")
    draft = parse_draft(reply([task(), second]), ALLOWED, 8)

    result = write_spec(draft, tmp_path / "specs", repo, private=False, write_tests=True)
    assert (result.spec_dir / "spec.md").read_text().startswith("# CSV helpers")
    assert [p.name for p in result.task_files] == ["01-read-csv-into-dicts.md", "02-write-csv-from-dicts.md"]
    assert existing.read_text() == "# mine\n"
    assert result.tests_skipped == [existing]
    assert result.tests_written == [repo / "tests" / "test_csv_write.py"]
    with pytest.raises(SpecError, match="already exists"):
        write_spec(draft, tmp_path / "specs", repo, private=False, write_tests=True)


def test_no_tests_flag_writes_task_files_only(tmp_path):
    draft = parse_draft(reply(), ALLOWED, 8)
    result = write_spec(draft, tmp_path / "specs", tmp_path, private=False, write_tests=False)
    assert result.tests_written == [] and not (tmp_path / "tests").exists()


class ScriptedGateway:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, model, system, user):
        self.calls.append((model, user))
        return ChatResult(self.replies.pop(0), model, 100, 200, 0.01, 0.5)


def test_draft_repairs_one_bad_reply_and_logs_as_spec():
    gw = ScriptedGateway(["not json", reply()])
    log = CallLog(":memory:")
    draft, model, _ = draft_spec(gw, log, Settings(), parse_idea("Add CSV helpers to textkit please."), "src/x.py")
    assert draft.title == "CSV helpers" and model == "frontier"
    assert "was rejected" in gw.calls[1][1]
    summary = log.summary()
    assert summary.runs == 0  # spec runs don't count as task runs
    assert round(summary.total_cost_usd, 2) == 0.02


def test_draft_gives_up_after_one_repair():
    gw = ScriptedGateway(["nope", "still nope"])
    with pytest.raises(SpecError, match="not valid JSON"):
        draft_spec(gw, CallLog(":memory:"), Settings(), parse_idea("Add CSV helpers to textkit please."), "")


def test_private_idea_stays_local_and_public_idea_is_redacted():
    secret = "ghp_" + "Qq12" * 9
    private_gw = ScriptedGateway([reply()])
    idea = parse_idea(f"---\nprivate: true\n---\nUse token {secret} to call the client API.")
    draft_spec(private_gw, CallLog(":memory:"), Settings(), idea, "")
    assert private_gw.calls[0][0] == "local-code" and secret in private_gw.calls[0][1]

    public_gw = ScriptedGateway([reply()])
    idea = parse_idea(f"Use token {secret} to call the client API from textkit.")
    _, _, redactions = draft_spec(public_gw, CallLog(":memory:"), Settings(), idea, "")
    assert public_gw.calls[0][0] == "frontier" and secret not in public_gw.calls[0][1]
    assert redactions == 1


def test_cli_spec_end_to_end(tmp_path, monkeypatch):
    from sdlc import cli

    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    idea = tmp_path / "idea.md"
    idea.write_text("Add CSV helpers to textkit that read rows into dicts.")
    monkeypatch.setattr(cli.Gateway, "from_env", classmethod(lambda c, *a: ScriptedGateway([reply()])))
    code = cli.main(["spec", str(idea), "--repo", str(repo), "--out", str(tmp_path / "specs")])
    assert code == 0
    assert (tmp_path / "specs" / "csv-helpers" / "tasks" / "01-read-csv-into-dicts.md").exists()
    assert (repo / "tests" / "test_csv_read.py").read_text() == TEST_CODE
