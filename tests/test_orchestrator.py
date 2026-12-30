import subprocess
from pathlib import Path

from sdlc.calllog import CallLog
from sdlc.config import Settings
from sdlc.executor import AgentResult
from sdlc.gateway import ChatResult
from sdlc.orchestrator import Orchestrator, parse_review
from sdlc.task import Task
from sdlc.verify import Verifier, VerifyResult
from sdlc.worktree import Worktree

REVIEW_JSON = '{"verdict": "approve", "summary": "Looks right.", "issues": []}'


class FakeGateway:
    def __init__(self):
        self.models = []

    def chat(self, model, system, user):
        self.models.append(model)
        content = REVIEW_JSON if "reviewer" in system else "1. Do the thing."
        return ChatResult(content, model, 10, 5, 0.001 if model == "frontier" else None, 0.1)


class FakeAgent:
    def __init__(self):
        self.models = []

    def run(self, workdir, model, prompt):
        self.models.append(model)
        return AgentResult(True, "done", 0.1)


class ScriptedChecker:
    """Fails the first `fails` checks, then passes."""

    def __init__(self, fails):
        self.fails = fails

    def run(self, workdir, command):
        self.fails -= 1
        return VerifyResult(self.fails < 0, "FAILED test_x", 0.1)


class FakeWorkspace:
    path = Path(".")
    branch = "sdlc/test"

    def commit_all(self, message):
        return False

    def diff(self):
        return "+ change"


TASK = Task(title="T", goal="Do it", test="true")


def make(fails, private=False):
    log = CallLog(":memory:")
    gw, agent = FakeGateway(), FakeAgent()
    orch = Orchestrator(Settings(), gw, agent, ScriptedChecker(fails), log)
    task = TASK.model_copy(update={"private": private})
    return orch.run(task, FakeWorkspace()), gw, agent, log


def test_local_pass_needs_no_escalation():
    result, gw, agent, log = make(fails=0)
    assert (result.outcome, result.handled_by) == ("passed", "local")
    assert agent.models == ["local-code"]
    assert gw.models == ["frontier", "frontier"]  # plan and review
    assert result.review.verdict == "approve"


def test_escalates_after_two_local_failures():
    result, _, agent, log = make(fails=2)
    assert (result.outcome, result.handled_by) == ("passed", "frontier")
    assert agent.models == ["local-code", "local-code", "frontier"]
    assert log.summary().handled_locally == 0


def test_reports_failure_when_every_lane_fails():
    result, gw, agent, _ = make(fails=10)
    assert (result.outcome, result.handled_by) == ("failed", None)
    assert len(agent.models) == 3
    assert result.review is None
    assert "FAILED" in result.report_markdown()


def test_private_task_never_calls_frontier():
    result, gw, agent, _ = make(fails=10, private=True)
    assert "frontier" not in gw.models + agent.models
    assert agent.models == ["local-code", "local-code"]


def test_bad_review_json_becomes_a_change_request():
    review = parse_review("not json")
    assert review.verdict == "changes"
    assert parse_review("```json\n" + REVIEW_JSON + "\n```").verdict == "approve"


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class FileWritingAgent:
    def run(self, workdir, model, prompt):
        (Path(workdir) / "done.txt").write_text("ok\n")
        return AgentResult(True, "wrote done.txt", 0.1)


def test_end_to_end_with_real_git_worktree(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "user.email", "t@t")

    wt = Worktree.create(repo, tmp_path / "wts", "sdlc/e2e")
    orch = Orchestrator(Settings(), FakeGateway(), FileWritingAgent(), Verifier(30), CallLog(":memory:"))
    result = orch.run(Task(title="E2E", goal="Write done.txt", test="test -f done.txt"), wt)

    assert (result.outcome, result.handled_by) == ("passed", "local")
    assert wt.has_changes()
    assert "done.txt" in wt.diff()
    wt.remove()


class RecordingGateway(FakeGateway):
    def __init__(self):
        super().__init__()
        self.prompts = []

    def chat(self, model, system, user):
        self.prompts.append((model, user))
        return super().chat(model, system, user)


class RecordingAgent(FakeAgent):
    def __init__(self):
        super().__init__()
        self.prompts = []

    def run(self, workdir, model, prompt):
        self.prompts.append((model, prompt))
        return super().run(workdir, model, prompt)


SECRET = "ghp_" + "Zz09" * 9


def test_secrets_are_redacted_only_for_frontier_models():
    gw, agent = RecordingGateway(), RecordingAgent()
    orch = Orchestrator(Settings(), gw, agent, ScriptedChecker(fails=2), CallLog(":memory:"))
    task = Task(title="T", goal=f"Rotate the token {SECRET} in the config", test="true")
    result = orch.run(task, FakeWorkspace())

    frontier_text = [u for m, u in gw.prompts if m == "frontier"] + [p for m, p in agent.prompts if m == "frontier"]
    local_text = [p for m, p in agent.prompts if m == "local-code"]
    assert frontier_text and all(SECRET not in t for t in frontier_text)
    assert all(SECRET in t for t in local_text)
    assert result.redactions >= 2
    assert "Secrets redacted" in result.report_markdown()


def test_private_path_keeps_task_local():
    settings = Settings()
    settings.privacy.private_paths = ["clients/**"]
    gw, agent = FakeGateway(), FakeAgent()
    orch = Orchestrator(settings, gw, agent, ScriptedChecker(fails=10), CallLog(":memory:"))
    task = Task(title="T", goal="Fix it", test="true", files=["clients/acme/report.py"])
    result = orch.run(task, FakeWorkspace())
    assert "frontier" not in gw.models + agent.models
    assert "matches a private path" in result.kept_local_reason


def test_secret_in_scoped_file_keeps_task_local(tmp_path):
    (tmp_path / "settings.py").write_text(f"TOKEN = '{SECRET}'\n")

    class Workspace(FakeWorkspace):
        path = tmp_path

    gw, agent = FakeGateway(), FakeAgent()
    orch = Orchestrator(Settings(), gw, agent, ScriptedChecker(fails=0), CallLog(":memory:"))
    result = orch.run(Task(title="T", goal="Fix it", test="true", files=["settings.py"]), Workspace())
    assert gw.models == ["local-code", "local-code"]
    assert "settings.py contains a secret (github-token, line 1)" == result.kept_local_reason
