"""End-to-end tests for the `diffsage pr` progress spinner.

These began as strict expected failures for a bug found in the v1.3.1 review:
regenerate opened a new spinner but reported attempts on the first, closed one.
"""

import json
from contextlib import contextmanager
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.git.client import GitClient
from diffsage.ui.pull_request_view import PullRequestView
from tests.helpers import run_git

runner = CliRunner()


class RecordingStatus:
    """Stands in for a Rich status spinner and records every message shown."""

    def __init__(self) -> None:
        self.messages: list[str] = []

    def update(self, message: str) -> None:
        self.messages.append(message)


@pytest.fixture
def recorded_statuses(monkeypatch) -> list[RecordingStatus]:
    """Replace the PR view's spinner; each generating() call adds one recorder."""

    statuses: list[RecordingStatus] = []

    @contextmanager
    def recording_generating(_self):
        status = RecordingStatus()
        statuses.append(status)
        yield status

    monkeypatch.setattr(PullRequestView, "generating", recording_generating)

    return statuses


@pytest.fixture
def screen(monkeypatch) -> dict:
    """What the checks spinner showed, and every git command with whether a spinner was
    showing (not paused) while it ran."""

    record: dict = {"spinner_text": [], "git": [], "showing": False}

    @contextmanager
    def recording_checking(_self, message):
        status = RecordingStatus()
        status.messages.append(message)
        record["spinner_text"] = status.messages
        record["showing"] = True
        try:
            yield status
        finally:
            record["showing"] = False

    @contextmanager
    def recording_paused(_self, _status):
        record["showing"] = False
        try:
            yield
        finally:
            record["showing"] = True

    monkeypatch.setattr(PullRequestView, "checking", recording_checking)
    monkeypatch.setattr(PullRequestView, "paused", recording_paused)

    real_run = GitClient._run_git_command

    def recording_run(self, args, input_text=None):
        record["git"].append((args[0], record["showing"]))
        return real_run(self, args, input_text)

    monkeypatch.setattr(GitClient, "_run_git_command", recording_run)

    return record


@pytest.fixture
def pushed_feature_branch(git_repo: Path, git_remote: Path) -> Path:
    run_git(["switch", "-c", "feature/spinner"], git_repo)
    (git_repo / "spinner.py").write_text("print('spin')\n")
    run_git(["add", "spinner.py"], git_repo)
    run_git(["commit", "-m", "feat: add spinner script"], git_repo)
    run_git(["push", "-u", "origin", "feature/spinner"], git_repo)

    assert run_git(["branch", "--list", "feature/spinner"], git_remote).stdout.strip()

    return git_repo


DRAFT = json.dumps(
    {
        "title": "Add spinner script",
        "summary": "Adds a script.",
        "why": "Needed.",
        "changes": [],
        "testing": [],
        "risks": [],
        "reviewer_focus": [],
        "breaking_changes": [],
    }
)


@pytest.mark.usefixtures("pushed_feature_branch", "fake_gh")
def test_pr_first_generation_reports_attempt(fake_provider, recorded_statuses) -> None:
    fake_provider.queue(DRAFT)

    runner.invoke(app, ["pr"], input="n\n")

    assert recorded_statuses[0].messages == ["Generating pull request draft... Attempt 1/4"]


@pytest.mark.usefixtures("pushed_feature_branch", "fake_gh")
def test_pr_regenerate_reports_attempt_on_its_own_spinner(fake_provider, recorded_statuses) -> None:
    """Regression: regenerate opened a new spinner, but attempts were reported on the
    first, already closed spinner, so the new one never showed them."""

    fake_provider.queue(DRAFT, DRAFT)

    result = runner.invoke(app, ["pr"], input="r\nn\n")

    assert result.exit_code == 0, result.output
    assert len(recorded_statuses) == 2
    assert recorded_statuses[1].messages == ["Generating pull request draft... Attempt 1/4"]


@pytest.mark.usefixtures("pushed_feature_branch", "fake_gh")
def test_pr_spinner_names_each_check_in_one_line(fake_provider, screen) -> None:
    """One spinner, updated in place, so no progress lines are left behind."""

    fake_provider.queue(DRAFT)

    result = runner.invoke(app, ["pr"], input="n\n")

    assert result.exit_code == 0, result.output
    assert screen["spinner_text"] == [
        "Checking your branch...",
        "Checking that origin has feature/spinner...",
        "Checking GitHub for an open pull request...",
        "Checking CI for the pushed commit...",
        "Comparing with origin/main...",
    ]


@pytest.mark.usefixtures("pushed_feature_branch", "fake_gh")
def test_origin_is_contacted_once_with_the_spinner_paused(fake_provider, screen) -> None:
    """Regression: a spinner ran while Git contacted origin over SSH. SSH's "Enter
    passphrase" question was erased by the spinner's redraws, so `diffsage pr` looked
    frozen while SSH waited; and two connections meant two passphrase questions."""

    fake_provider.queue(DRAFT)

    runner.invoke(app, ["pr"], input="n\n")

    network = [
        (command, showing)
        for command, showing in screen["git"]
        if command in ("ls-remote", "fetch")
    ]
    assert network == [("fetch", False)]
