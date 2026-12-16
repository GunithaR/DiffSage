"""End-to-end tests for --verbose on `diffsage commit` and `diffsage pr`.

--verbose explains on stderr what DiffSage decided and how long each step took. It must
never show the diff, the prompt, the AI's reply or a key, and never touch stdout.
"""

import json
import logging
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exceptions import RateLimitError
from diffsage.exit_codes import ExitCode
from tests.fakes import FakeProvider
from tests.helpers import run_git

runner = CliRunner()

# A verbose line: the seconds since the command started, then the message.
VERBOSE_LINE = re.compile(r"^\[ *\d+\.\d\ds\] \S")

DRAFT = json.dumps(
    {
        "title": "Add greeting script",
        "summary": "Adds a script that prints a greeting.",
        "why": "Gives new users a first command to run.",
        "changes": ["Add greeting.py."],
        "testing": ["Testing status was not provided."],
        "risks": [],
        "reviewer_focus": ["The greeting text."],
        "breaking_changes": [],
    }
)


def flat(output: str) -> str:
    return " ".join(output.split())


def stage_file(repo: Path, name: str = "greeting.py", content: str = "print('hello')\n") -> None:
    (repo / name).write_text(content)
    run_git(["add", name], repo)


@pytest.fixture
def feature_branch(git_repo: Path, git_remote: Path) -> Path:  # noqa: ARG001
    """A pushed feature branch with one commit ahead of main."""

    run_git(["switch", "-c", "feature/greeting"], git_repo)
    stage_file(git_repo)
    run_git(["commit", "-m", "feat: add greeting script"], git_repo)
    run_git(["push", "-u", "origin", "feature/greeting"], git_repo)

    return git_repo


@pytest.mark.parametrize("flag", ["--verbose", "-v"])
def test_commit_verbose_explains_each_step_on_stderr(git_repo, fake_provider, flag) -> None:
    stage_file(git_repo)
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit", "--dry-run", flag])

    assert result.exit_code == 0, result.output
    verbose = flat(result.stderr)
    assert "Configuration from: built-in defaults" in verbose
    assert "Settings: provider gemini, model" in verbose
    assert "API key: stored profile 'default' for gemini." in verbose
    assert "Staged diff: 1 file(s)," in verbose
    assert "Diff sent to the AI:" in verbose
    assert "0 secret value(s) redacted." in verbose
    assert "AI request:" in verbose
    assert "AI reply: attempt 1/4," in verbose
    assert "finish reason STOP." in verbose
    assert all(VERBOSE_LINE.match(line) for line in result.stderr.splitlines()), result.stderr
    # The result itself is unchanged and stays on stdout.
    assert "Suggested Commit Message" in result.stdout
    assert "Configuration from" not in result.stdout


def test_without_verbose_nothing_extra_is_shown(git_repo, fake_provider) -> None:
    stage_file(git_repo)
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    assert "AI request" not in result.output


def test_verbose_never_shows_the_diff_the_prompt_the_reply_or_keys(git_repo, monkeypatch) -> None:
    fake_provider = FakeProvider()
    monkeypatch.setattr(
        "diffsage.services.ai_service.create_provider", lambda _settings, _key: fake_provider
    )
    monkeypatch.setenv("DIFFSAGE_API_KEY", "env-key-must-stay-private")
    stage_file(
        git_repo,
        "settings.py",
        'GREETING = "line-only-in-the-diff"\nAPI_KEY = "sk-test-0123456789abcdefghij"\n',
    )
    fake_provider.queue("feat: add reply-only-in-the-answer")

    result = runner.invoke(app, ["commit", "--dry-run", "--verbose"])

    assert result.exit_code == 0, result.output
    assert "API key: from DIFFSAGE_API_KEY." in result.stderr
    assert "1 secret value(s) redacted." in flat(result.stderr)
    for private in (
        "line-only-in-the-diff",
        "sk-test-0123456789abcdefghij",
        "env-key-must-stay-private",
        "reply-only-in-the-answer",
    ):
        assert private not in result.stderr
    # No line of the prompt either (short lines such as "Branch:" are not unique).
    prompt_lines = {line for line in fake_provider.prompts[0].splitlines() if len(line) > 20}
    assert not [line for line in prompt_lines if line in result.stderr]


def test_verbose_reports_retries(git_repo, fake_provider) -> None:
    stage_file(git_repo)
    fake_provider.queue(RateLimitError("Gemini API rate limit exceeded."), "feat: add greeting")

    result = runner.invoke(app, ["commit", "--dry-run", "--verbose"])

    assert result.exit_code == 0, result.output
    assert "Attempt 1/4 failed (RateLimitError); retrying in" in result.stderr
    assert "AI reply: attempt 2/4," in result.stderr


def test_verbose_shows_the_failure_too(git_repo, fake_provider) -> None:
    stage_file(git_repo)
    fake_provider.queue(RateLimitError("Gemini API rate limit exceeded.", retry_after=3600))

    result = runner.invoke(app, ["commit", "--dry-run", "--verbose"])

    assert result.exit_code == ExitCode.AI_PROVIDER
    assert "Attempt 1/4 failed (RateLimitError); not retrying." in result.stderr
    assert "commit command failed: Gemini API rate limit exceeded." in flat(result.stderr)


def test_verbose_keeps_json_output_clean(git_repo, fake_provider) -> None:
    stage_file(git_repo)
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit", "--dry-run", "--json", "--verbose"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["ok"] is True
    assert "AI request:" in result.stderr


def test_command_line_flags_are_named_as_a_source(git_repo, fake_provider) -> None:
    stage_file(git_repo)
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(
        app, ["commit", "--dry-run", "--verbose", "--model", "flag-model", "--timeout", "90"]
    )

    assert result.exit_code == 0, result.output
    verbose = flat(result.stderr)
    assert "command line --model, --timeout (later ones win)." in verbose
    assert "model flag-model," in verbose
    assert "timeout 90 s," in verbose


@pytest.mark.usefixtures("feature_branch")
def test_pr_verbose_explains_the_checks(fake_provider, fake_gh) -> None:  # noqa: ARG001
    fake_provider.queue(DRAFT)

    result = runner.invoke(app, ["pr", "--dry-run", "--verbose"])

    assert result.exit_code == 0, result.output
    verbose = flat(result.stderr)
    assert "Fetched origin." in verbose
    assert "Base branch: main (origin's default branch)." in verbose
    assert "origin/feature/greeting is at the same commit as your branch." in verbose
    assert "GitHub CLI (gh) is installed." in verbose
    assert "no open pull request from feature/greeting into main." in verbose
    assert "Comparing with origin/main, fetched just now." in verbose
    assert "No pull request template in the repository." in verbose
    assert "Diff against origin/main: 1 file(s)," in verbose
    assert "AI request:" in verbose
    assert ", JSON reply." in verbose
    assert "AI reply: attempt 1/4," in verbose


def test_verbose_is_switched_off_after_the_command(git_repo, fake_provider) -> None:
    root_logger = logging.getLogger()
    handlers, level = list(root_logger.handlers), root_logger.level
    stage_file(git_repo)
    fake_provider.queue("feat: add greeting script")

    runner.invoke(app, ["commit", "--dry-run", "--verbose"])

    assert root_logger.handlers == handlers
    assert root_logger.level == level


def test_diffsage_dash_v_is_still_the_version() -> None:
    result = runner.invoke(app, ["-v"])

    assert result.exit_code == 0
    assert re.fullmatch(r"\d+\.\d+\.\d+.*\n", result.stdout)
