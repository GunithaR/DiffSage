"""End-to-end tests for `diffsage hooks install` / `uninstall`, with real `git commit` runs."""

import os
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()

posix_shell = pytest.mark.skipif(os.name == "nt", reason="hook scripts need a POSIX shell")


def flat(output: str) -> str:
    return " ".join(output.split())


def hooks(repo: Path) -> Path:
    return (repo / ".git" / "hooks").resolve()


@pytest.fixture
def separate_home(tmp_path, monkeypatch) -> None:
    """The hooks run DiffSage as its own process: keep its config and logs in tmp_path."""

    for variable in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(variable, str(tmp_path / "home"))


def git_commit(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "commit", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8"
    )


def stage_file(repo: Path, name: str) -> None:
    (repo / name).write_text(f"{name}\n")
    run_git(["add", name], repo)


def test_install_and_uninstall(git_repo) -> None:
    installed = runner.invoke(app, ["hooks", "install"])
    uninstalled = runner.invoke(app, ["hooks", "uninstall"])

    assert installed.exit_code == 0, installed.output
    assert f"✓ Installed prepare-commit-msg: {hooks(git_repo) / 'prepare-commit-msg'}" in (
        installed.output
    )
    assert f"✓ Installed commit-msg: {hooks(git_repo) / 'commit-msg'}" in installed.output
    assert uninstalled.exit_code == 0, uninstalled.output
    assert f"✓ Removed commit-msg: {hooks(git_repo) / 'commit-msg'}" in uninstalled.output


def test_install_reports_the_hook_it_kept(git_repo) -> None:
    (git_repo / ".git" / "hooks" / "commit-msg").write_text("#!/bin/sh\nexit 0\n")

    result = runner.invoke(app, ["hooks", "install"])

    assert result.exit_code == 0, result.output
    assert (
        "The hook that was there is kept as commit-msg.pre-diffsage and still runs first."
        in flat(result.output)
    )


def test_uninstall_reports_a_hook_it_left_alone(git_repo) -> None:
    (git_repo / ".git" / "hooks" / "commit-msg").write_text("#!/bin/sh\nexit 0\n")

    result = runner.invoke(app, ["hooks", "uninstall"])

    assert result.exit_code == 0, result.output
    assert "! commit-msg was not written by DiffSage, so it was left alone" in flat(result.output)
    assert "prepare-commit-msg was not installed, so there was nothing to remove." in flat(
        result.output
    )


def test_a_conflict_fails_with_the_git_exit_code(git_repo) -> None:
    (git_repo / ".git" / "hooks" / "commit-msg").write_text("#!/bin/sh\nexit 0\n")
    (git_repo / ".git" / "hooks" / "commit-msg.pre-diffsage").write_text("#!/bin/sh\nexit 0\n")

    result = runner.invoke(app, ["hooks", "install"])

    assert result.exit_code == ExitCode.GIT
    assert "Move one of the two files away" in flat(result.output)


@pytest.mark.parametrize("command", ["install", "uninstall"])
def test_outside_a_repository(command) -> None:
    result = runner.invoke(app, ["hooks", command])

    assert result.exit_code == ExitCode.GIT
    assert "✗ Not inside a Git repository." in flat(result.output)


def test_run_is_hidden_and_checks_the_hook_name() -> None:
    help_text = runner.invoke(app, ["hooks", "--help"]).output
    unknown = runner.invoke(app, ["hooks", "run", "pre-push"])

    assert "install" in help_text and "uninstall" in help_text
    assert " run " not in help_text
    assert unknown.exit_code == ExitCode.USAGE
    assert "Unknown hook 'pre-push'" in flat(unknown.output)


@posix_shell
@pytest.mark.usefixtures("separate_home")
def test_git_commit_runs_the_installed_hooks(git_repo) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "a.txt")

    result = git_commit(git_repo, "-m", "feat: add a.txt")

    assert result.returncode == 0, result.stdout + result.stderr
    assert run_git(["log", "-1", "--format=%s"], git_repo).stdout.strip() == "feat: add a.txt"


@posix_shell
@pytest.mark.usefixtures("separate_home")
def test_the_kept_hook_still_runs_first_and_can_still_reject(git_repo) -> None:
    kept = git_repo / ".git" / "hooks" / "commit-msg"
    kept.write_text('#!/bin/sh\necho "team hook saw $1" >> team-hook.log\ngrep -q approved "$1"\n')
    kept.chmod(0o755)
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "a.txt")

    rejected = git_commit(git_repo, "-m", "feat: add a.txt")
    accepted = git_commit(git_repo, "-m", "feat: add a.txt, approved")

    assert rejected.returncode != 0
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
    assert (git_repo / "team-hook.log").read_text().count("team hook saw") == 2


@posix_shell
def test_without_diffsage_the_commit_still_goes_ahead(git_repo, monkeypatch) -> None:
    """The Python that installed the hook is gone and diffsage is not on PATH."""

    monkeypatch.setattr("diffsage.commands.wiring.sys.executable", "/nonexistent/python")
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "a.txt")
    git = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True)
    monkeypatch.setenv("PATH", str(Path(git.stdout.strip()).parent))

    result = git_commit(git_repo, "-m", "feat: add a.txt")

    assert result.returncode == 0, result.stdout + result.stderr
