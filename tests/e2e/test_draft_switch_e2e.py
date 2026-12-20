"""The hook's AI draft turned off: no AI call, an empty editor, and the check still runs."""

import os
import subprocess

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.models.hooks import HookAction
from tests.helpers import run_git

runner = CliRunner()

posix_shell = pytest.mark.skipif(os.name == "nt", reason="hook scripts need a POSIX shell")

GIT_COMMENTS = "\n# Please enter the commit message for your changes.\n"


def flat(output: str) -> str:
    return " ".join(output.split())


def hooks(repo):
    return repo / ".git" / "hooks"


def test_with_the_draft_off_the_ai_is_not_asked(git_repo, fake_provider, monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_DRAFT", "off")
    (git_repo / "cart.py").write_text("cart\n")
    run_git(["add", "cart.py"], git_repo)
    message_file = git_repo / ".git" / "COMMIT_EDITMSG"
    message_file.write_text(GIT_COMMENTS)

    result = runner.invoke(app, ["hooks", "run", "prepare-commit-msg", str(message_file)])

    assert result.exit_code == 0, result.output
    assert result.output == ""
    assert message_file.read_text() == GIT_COMMENTS
    assert fake_provider.prompts == []


def test_check_only_installs_only_the_check(git_repo) -> None:
    result = runner.invoke(app, ["hooks", "install", "--check-only"])

    assert result.exit_code == 0, result.output
    assert "✓ Installed commit-msg" in result.output
    assert "prepare-commit-msg" not in result.output
    assert (hooks(git_repo) / "commit-msg").exists()
    assert not (hooks(git_repo) / "prepare-commit-msg").exists()


def test_check_only_removes_the_draft_hook_installed_before(git_repo) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0

    result = runner.invoke(app, ["hooks", "install", "--check-only"])

    assert result.exit_code == 0, result.output
    assert "✓ Removed prepare-commit-msg" in result.output
    assert "✓ commit-msg is already installed" in result.output
    assert not (hooks(git_repo) / "prepare-commit-msg").exists()


def test_check_only_puts_back_a_team_draft_hook(git_repo) -> None:
    from diffsage.git.client import GitClient
    from diffsage.services.hook_service import HookService

    team_hook = hooks(git_repo) / "prepare-commit-msg"
    team_hook.write_text("#!/bin/sh\necho team\n")
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0

    changes = HookService(GitClient(git_repo), "/usr/bin/python3").install(check_only=True)

    assert changes[0].action is HookAction.RESTORED
    assert team_hook.read_text() == "#!/bin/sh\necho team\n"


def test_config_show_says_who_turned_it_off(git_repo, monkeypatch) -> None:
    monkeypatch.setenv("COLUMNS", "400")
    (git_repo / ".diffsage.toml").write_text("[hooks]\ndraft = false\n")

    result = runner.invoke(app, ["config", "show"])

    assert result.exit_code == 0, result.output
    assert "draft false .diffsage.toml" in flat(result.output.replace("│", ""))


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai")
def test_git_commit_with_the_draft_off(git_repo, editor_sees, hook_process_ai, monkeypatch):
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    (git_repo / "cart.py").write_text("cart\n")
    run_git(["add", "cart.py"], git_repo)
    monkeypatch.setenv("DIFFSAGE_DRAFT", "off")

    def commit(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "commit", *args],
            cwd=git_repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    plain = commit()
    rejected = commit("-m", "fixed stuff")

    # The editor saw only Git's comments: Git aborts the empty message itself.
    assert editor_sees.read_text().lstrip().startswith("# Please enter")
    assert "Aborting commit due to empty commit message." in plain.stderr
    assert hook_process_ai.read_text() == ""
    # The check still runs.
    assert rejected.returncode != 0
    assert "Commit cancelled" in rejected.stderr
