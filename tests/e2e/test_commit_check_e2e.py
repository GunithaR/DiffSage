"""End-to-end tests for `diffsage commit --check`: no AI, no API key, no terminal."""

import json
import os
import stat
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()


def flat(output: str) -> str:
    return " ".join(output.split())


def message_file(tmp_path: Path, text: str) -> str:
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(text)
    return str(path)


@pytest.fixture
def no_terminal(monkeypatch) -> None:
    monkeypatch.setattr("diffsage.commands.options.stdin_is_terminal", lambda: False)


@pytest.mark.usefixtures("no_terminal")
def test_a_valid_message_passes_without_an_api_key_or_terminal(tmp_path) -> None:
    """No credential fixture: --check must never create an AI provider."""

    result = runner.invoke(app, ["commit", "--check", message_file(tmp_path, "feat: add x\n")])

    assert result.exit_code == 0, result.output
    assert "✓ Commit message follows Conventional Commits." in result.output


def test_an_invalid_message_fails_with_exit_code_9(tmp_path) -> None:
    result = runner.invoke(app, ["commit", "--check", message_file(tmp_path, "wip: stuff\n")])

    assert result.exit_code == ExitCode.CHECK_FAILED == 9
    assert (
        "✗ The commit message does not follow Conventional Commits. 'wip' is not a "
        "Conventional Commit type." in flat(result.output)
    )


def test_the_message_can_come_from_stdin() -> None:
    result = runner.invoke(app, ["commit", "--check", "-"], input="fix: correct typo\n")

    assert result.exit_code == 0, result.output


def test_check_json(tmp_path) -> None:
    valid = runner.invoke(
        app, ["commit", "--check", message_file(tmp_path, "feat(cli)!: add x\n"), "--json"]
    )
    invalid = runner.invoke(app, ["commit", "--check", "-", "--json"], input="added things\n")

    document = json.loads(valid.stdout)
    assert (document["ok"], document["valid"], document["skipped"]) == (True, True, None)
    assert document["message"]["header"] == "feat(cli)!: add x"
    assert document["message"]["breaking"] is True
    assert invalid.exit_code == 9
    assert json.loads(invalid.stdout)["error"]["kind"] == "check_failed"


def test_an_unreadable_file_is_a_usage_error(tmp_path) -> None:
    result = runner.invoke(app, ["commit", "--check", str(tmp_path / "missing")])

    assert result.exit_code == ExitCode.USAGE
    assert "Cannot read the commit message file" in flat(result.output)


@pytest.mark.parametrize("extra", [["--yes"], ["--dry-run"], ["--model", "x"]])
def test_check_cannot_be_combined_with_generating_options(tmp_path, extra) -> None:
    result = runner.invoke(app, ["commit", "--check", message_file(tmp_path, "feat: x\n"), *extra])

    assert result.exit_code == ExitCode.USAGE
    assert "--check cannot be combined" in flat(result.output)


@pytest.fixture
def commit_msg_hook(git_repo: Path, tmp_path: Path, monkeypatch) -> Path:
    """A real commit-msg hook that runs DiffSage, as a team would install it."""

    # The hook runs DiffSage as its own process: keep its config and logs in tmp_path.
    for variable in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(variable, str(tmp_path / "home"))

    python = sys.executable.replace("\\", "/")
    hook = git_repo / ".git" / "hooks" / "commit-msg"
    hook.write_text(
        f'#!/bin/sh\nexec "{python}" -c "from diffsage.cli import app; app()" commit --check "$1"\n'
    )
    hook.chmod(hook.stat().st_mode | stat.S_IEXEC)
    return git_repo


def git_commit(repo: Path, *args: str):
    import subprocess

    return subprocess.run(
        ["git", "commit", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8"
    )


@pytest.mark.skipif(os.name == "nt", reason="hook scripts need a POSIX shell")
def test_the_hook_rejects_a_bad_message_and_accepts_a_good_one(commit_msg_hook) -> None:
    repo = commit_msg_hook
    (repo / "a.txt").write_text("a\n")
    run_git(["add", "a.txt"], repo)

    rejected = git_commit(repo, "-m", "updated stuff")
    accepted = git_commit(repo, "-m", "feat: add a.txt")

    assert rejected.returncode != 0
    assert "does not follow Conventional Commits" in flat(rejected.stdout + rejected.stderr)
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
    assert run_git(["log", "-1", "--format=%s"], repo).stdout.strip() == "feat: add a.txt"


@pytest.mark.skipif(os.name == "nt", reason="hook scripts need a POSIX shell")
def test_the_hook_does_not_block_a_merge_commit(commit_msg_hook) -> None:
    repo = commit_msg_hook
    run_git(["switch", "-c", "feature/x"], repo)
    (repo / "x.txt").write_text("x\n")
    run_git(["add", "x.txt"], repo)
    run_git(["commit", "--no-verify", "-m", "feat: add x"], repo)
    run_git(["switch", "main"], repo)
    (repo / "y.txt").write_text("y\n")
    run_git(["add", "y.txt"], repo)
    run_git(["commit", "--no-verify", "-m", "feat: add y"], repo)

    merged = git_commit(repo, "--allow-empty", "-m", "Merge branch 'feature/x'")

    assert merged.returncode == 0, merged.stdout + merged.stderr


def test_check_help_shows_the_help_instead_of_reading_a_file() -> None:
    """Regression: `--check --help` read a commit message file named --help."""

    result = runner.invoke(app, ["commit", "--check", "--help"])

    assert result.exit_code == 0, result.output
    assert "--check" in result.output
    assert "Cannot read" not in result.output


@pytest.mark.parametrize("option", ["--yes", "--json", "-y"])
def test_an_option_given_as_the_file_name_is_a_usage_error(option) -> None:
    result = runner.invoke(app, ["commit", "--check", option])

    assert result.exit_code == ExitCode.USAGE
    assert f"needs a commit message file, or - for standard input (got '{option}')" in flat(
        result.output
    )


def test_a_file_whose_name_starts_with_a_dash_can_still_be_checked(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "-message").write_text("feat: add x\n")

    result = runner.invoke(app, ["commit", "--check", "./-message"])

    assert result.exit_code == 0, result.output
