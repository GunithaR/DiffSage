"""DiffSage's hooks as people meet them: one whole journey with real `git commit` runs,
then the setups real repositories have (paths with spaces, core.hooksPath, subfolders,
worktrees, `git commit -v`, templates, another hook writing the message first).

Git runs every hook as its own process, with a fake AI loaded through PYTHONPATH."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from tests.helpers import init_git_repo_with_initial_commit, run_git

runner = CliRunner()

pytestmark = [
    pytest.mark.skipif(os.name == "nt", reason="hook scripts need a POSIX shell"),
    pytest.mark.usefixtures("separate_home"),
]

DRAFT = "fix(cart): round totals to two decimal places"


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8"
    )


def stage(repo: Path, name: str) -> None:
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{name} {path.stat().st_size if path.exists() else 0}\n")
    run_git(["add", name], repo)


def subject(repo: Path) -> str:
    return run_git(["log", "-1", "--format=%s"], repo).stdout.strip()


def head(repo: Path) -> str:
    return run_git(["rev-parse", "HEAD"], repo).stdout.strip()


def install() -> None:
    result = runner.invoke(app, ["hooks", "install"])
    assert result.exit_code == 0, result.output


def editor(tmp_path: Path, monkeypatch, name: str, script: str) -> None:
    """GIT_EDITOR runs `script` on the message file ($1), as a person would edit it."""

    path = tmp_path / f"{name}.sh"
    path.write_text(f"#!/bin/sh\n{script}\n")
    path.chmod(0o755)
    monkeypatch.setenv("GIT_EDITOR", str(path))


def ai_calls(calls: Path) -> int:
    return len(calls.read_text().splitlines())


def test_the_whole_journey(git_repo, tmp_path, monkeypatch, hook_process_ai) -> None:
    calls = hook_process_ai

    # A team hook is already there: it logs every message it sees.
    team_hook = git_repo / ".git" / "hooks" / "commit-msg"
    team_hook.write_text('#!/bin/sh\necho "team: $(head -1 "$1")" >> "$TEAM_LOG"\n')
    team_hook.chmod(0o755)
    team_log = tmp_path / "team.log"
    monkeypatch.setenv("TEAM_LOG", str(team_log))
    install()

    # 1. Plain commit: drafted, edited in the editor, checked, and shown after the editor.
    stage(git_repo, "cart.py")
    editor(tmp_path, monkeypatch, "edit", 'sed -i.bak "1s/two decimal places/cents/" "$1"')
    drafted = git(git_repo, "commit")
    assert drafted.returncode == 0, drafted.stderr
    assert subject(git_repo) == "fix(cart): round totals to cents"
    assert "✓ Commit message drafted." in drafted.stderr
    assert "round totals to cents" in drafted.stderr.split("follows Conventional Commits")[1]
    assert ai_calls(calls) == 1

    # 2. A bad -m message: cancelled with the reason; no AI call for a message given.
    stage(git_repo, "tax.py")
    before = head(git_repo)
    rejected = git(git_repo, "commit", "-m", "fixed tax")
    assert rejected.returncode != 0
    assert "Commit cancelled: the message does not follow Conventional Commits." in (
        " ".join(rejected.stderr.split())
    )
    assert head(git_repo) == before

    # 3. Fixed as the message says, without retyping it.
    editor(tmp_path, monkeypatch, "fix", 'sed -i.bak "1s/^fixed/fix:/" "$1"')
    fixed = git(git_repo, "commit", "-e", "-F", ".git/COMMIT_EDITMSG")
    assert fixed.returncode == 0, fixed.stderr
    assert subject(git_repo) == "fix: tax"

    # 4. Amend keeps its message: no draft, no AI call.
    editor(tmp_path, monkeypatch, "keep", "true")
    stage(git_repo, "tax.py")
    amended = git(git_repo, "commit", "--amend", "--no-edit")
    assert amended.returncode == 0, amended.stderr
    assert subject(git_repo) == "fix: tax"

    # 5. A merge goes through with Git's own message.
    run_git(["switch", "-c", "feature/x"], git_repo)
    stage(git_repo, "x.py")
    run_git(["commit", "-m", "feat: add x"], git_repo)
    run_git(["switch", "main"], git_repo)
    stage(git_repo, "y.py")
    run_git(["commit", "-m", "feat: add y"], git_repo)
    merged = git(git_repo, "merge", "--no-ff", "--no-edit", "feature/x")
    assert merged.returncode == 0, merged.stderr
    assert subject(git_repo).startswith("Merge branch 'feature/x'")

    assert ai_calls(calls) == 1
    # The team hook ran first for every commit the check saw.
    assert team_log.read_text().splitlines()[:3] == [
        "team: fix(cart): round totals to cents",
        "team: fixed tax",
        "team: fix: tax",
    ]

    # 6. Uninstall: the team's hook is back, and DiffSage checks nothing any more.
    assert runner.invoke(app, ["hooks", "uninstall"]).exit_code == 0
    assert "DiffSage" not in team_hook.read_text()
    stage(git_repo, "z.py")
    assert git(git_repo, "commit", "-m", "anything goes").returncode == 0
    assert team_log.read_text().splitlines()[-1] == "team: anything goes"


@pytest.fixture
def repo_with_spaces(git_repo, tmp_path, monkeypatch) -> Path:  # noqa: ARG001 (git config)
    """A repository in a folder with spaces, as in ~/My Projects/Shop App."""

    repo = tmp_path / "My Projects" / "Shop App"
    repo.mkdir(parents=True)
    init_git_repo_with_initial_commit(repo)
    monkeypatch.chdir(repo)
    return repo


@pytest.mark.usefixtures("hook_process_ai")
def test_paths_with_spaces(repo_with_spaces, tmp_path, monkeypatch, editor_sees) -> None:
    """The repository and the Python that installed the hook both have spaces in their
    paths, as with "Program Files" on Windows."""

    python = tmp_path / "Program Files" / "Python 3" / "python"
    python.parent.mkdir(parents=True)
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    python.chmod(0o755)
    monkeypatch.setattr("diffsage.commands.wiring.sys.executable", str(python))
    install()
    stage(repo_with_spaces, "cart.py")

    result = git(repo_with_spaces, "commit")

    assert result.returncode == 0, result.stderr
    assert editor_sees.read_text().startswith(DRAFT)
    assert subject(repo_with_spaces) == DRAFT


@pytest.mark.usefixtures("hook_process_ai")
def test_core_hooks_path_and_a_commit_from_a_subfolder(git_repo, editor_sees) -> None:
    run_git(["config", "core.hooksPath", ".githooks"], git_repo)
    install()
    subfolder = git_repo / "src" / "shop"
    stage(git_repo, "src/shop/cart.py")

    drafted = git(subfolder, "commit")
    rejected = git(subfolder, "commit", "--allow-empty", "-m", "wip")

    assert drafted.returncode == 0, drafted.stderr
    assert editor_sees.read_text().startswith(DRAFT)
    assert subject(git_repo) == DRAFT
    assert rejected.returncode != 0
    assert "Commit cancelled" in rejected.stderr


@pytest.mark.usefixtures("hook_process_ai")
def test_a_commit_in_a_linked_worktree(git_repo, tmp_path, editor_sees) -> None:
    install()
    worktree = tmp_path / "worktree"
    run_git(["worktree", "add", "-b", "feature/cart", str(worktree)], git_repo)
    stage(worktree, "cart.py")

    result = git(worktree, "commit")

    assert result.returncode == 0, result.stderr
    assert editor_sees.read_text().startswith(DRAFT)
    assert subject(worktree) == DRAFT


@pytest.mark.usefixtures("hook_process_ai")
def test_git_commit_verbose_keeps_the_diff_out_of_the_message(git_repo, editor_sees) -> None:
    install()
    stage(git_repo, "cart.py")

    result = git(git_repo, "commit", "-v")

    shown = editor_sees.read_text()
    assert result.returncode == 0, result.stderr
    assert shown.startswith(DRAFT)
    assert shown.index(DRAFT) < shown.index("# ------------------------ >8")
    assert "diff --git a/cart.py" in shown
    assert run_git(["log", "-1", "--format=%B"], git_repo).stdout.strip() == DRAFT


def test_a_commit_template_is_left_to_the_team(
    git_repo, tmp_path, editor_sees, hook_process_ai
) -> None:
    template = tmp_path / "template.txt"
    template.write_text("feat(scope): \n\nWhy:\n")
    run_git(["config", "commit.template", str(template)], git_repo)
    install()
    stage(git_repo, "cart.py")

    git(git_repo, "commit")

    assert editor_sees.read_text().startswith("feat(scope): \n\nWhy:")
    assert ai_calls(hook_process_ai) == 0


def test_a_message_from_the_kept_hook_is_not_replaced(
    git_repo, editor_sees, hook_process_ai
) -> None:
    """A team prepare-commit-msg hook that writes the ticket runs first and wins."""

    team_hook = git_repo / ".git" / "hooks" / "prepare-commit-msg"
    team_hook.write_text(
        '#!/bin/sh\nprintf "feat: SHOP-42 \\n%s" "$(cat "$1")" > "$1.new" && mv "$1.new" "$1"\n'
    )
    team_hook.chmod(0o755)
    install()
    stage(git_repo, "cart.py")

    result = git(git_repo, "commit")

    assert result.returncode == 0, result.stderr
    assert editor_sees.read_text().startswith("feat: SHOP-42")
    assert subject(git_repo) == "feat: SHOP-42"
    assert DRAFT not in editor_sees.read_text()
    # Seen before the AI is asked: no draft is made only to be thrown away.
    assert ai_calls(hook_process_ai) == 0


@pytest.mark.usefixtures("editor_sees")
def test_a_draft_with_non_ascii_text(git_repo, hook_process_ai, monkeypatch) -> None:
    monkeypatch.setenv("FAKE_AI_REPLY", "feat(menú): añadir café ☕ y crème brûlée")
    install()
    stage(git_repo, "menu.py")

    result = git(git_repo, "commit")

    assert result.returncode == 0, result.stderr
    assert subject(git_repo) == "feat(menú): añadir café ☕ y crème brûlée"
    assert ai_calls(hook_process_ai) == 1
