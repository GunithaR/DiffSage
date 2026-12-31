"""End-to-end tests for `diffsage hooks install` / `uninstall`, with real `git commit` runs."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from diffsage.services.hook_service import CANCEL_HINT
from tests.helpers import run_git

runner = CliRunner()

# Git for Windows runs hooks with its own sh, so the tests of a plain `git commit -m` run on
# Windows too. These need more of a Unix shell (an editor script, a PATH of their own).
posix_shell = pytest.mark.skipif(os.name == "nt", reason="the test itself needs a POSIX shell")


def flat(output: str) -> str:
    return " ".join(output.split())


def hooks(repo: Path) -> Path:
    return (repo / ".git" / "hooks").resolve()


def git_commit(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "commit", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8"
    )


def hide_diffsage(monkeypatch) -> None:
    """A PATH with Git but no diffsage, as some editors give the hooks they run."""

    git = subprocess.run(["sh", "-c", "command -v git"], capture_output=True, text=True)
    monkeypatch.setenv("PATH", os.pathsep.join([str(Path(git.stdout.strip()).parent), "/bin"]))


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
    # A misconfigured hook warns but never blocks the commit.
    assert unknown.exit_code == 0
    assert (
        "! DiffSage's pre-push hook failed: Unknown hook 'pre-push'. DiffSage's hooks are: "
        "prepare-commit-msg, commit-msg. The commit goes ahead."
    ) in flat(unknown.output)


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
    hide_diffsage(monkeypatch)

    result = git_commit(git_repo, "-m", "feat: add a.txt")

    assert result.returncode == 0, result.stdout + result.stderr
    # Never silently: the check that people count on did not happen.
    assert "! DiffSage was not found, so its commit-msg hook did nothing." in result.stderr


@posix_shell
@pytest.mark.usefixtures("separate_home")
def test_the_hooks_survive_a_homebrew_upgrade(git_repo, tmp_path, monkeypatch) -> None:
    """`brew upgrade` deletes the version that installed the hooks and links the new one."""

    cellar, link = tmp_path / "Cellar" / "diffsage", tmp_path / "opt" / "diffsage"
    link.parent.mkdir()

    for version in ("1.8.0", "1.9.0"):
        python = cellar / version / "libexec" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
        python.chmod(0o755)

    link.symlink_to(cellar / "1.8.0")
    installer = cellar / "1.8.0" / "libexec" / "bin" / "python"

    with monkeypatch.context() as patched:
        patched.setattr("diffsage.commands.wiring.sys.executable", str(installer))
        assert runner.invoke(app, ["hooks", "install"]).exit_code == 0

    shutil.rmtree(cellar / "1.8.0")
    link.unlink()
    link.symlink_to(cellar / "1.9.0")
    stage_file(git_repo, "a.txt")
    hide_diffsage(monkeypatch)

    rejected = git_commit(git_repo, "-m", "fixed stuff")

    assert rejected.returncode != 0
    assert "Commit cancelled" in rejected.stderr


# prepare-commit-msg: `diffsage hooks run prepare-commit-msg <file> [<source> [<commit>]]`

GIT_COMMENTS = "\n# Please enter the commit message for your changes.\n"


@pytest.fixture
def message_file(git_repo) -> Path:
    """Git's message file as Git writes it before prepare-commit-msg runs."""

    path = git_repo / ".git" / "COMMIT_EDITMSG"
    path.write_text(GIT_COMMENTS)
    return path


def prepare(message_file: Path, *source: str):
    return runner.invoke(app, ["hooks", "run", "prepare-commit-msg", str(message_file), *source])


def test_a_plain_commit_gets_the_draft(git_repo, message_file, fake_provider) -> None:
    stage_file(git_repo, "greet.sh")
    fake_provider.queue("```\nfeat: add greeting script\n\n- prints hello\n```")

    result = prepare(message_file)

    assert result.exit_code == 0, result.output
    # No panel yet: it is shown after the editor, with what is committed.
    assert "✓ Commit message drafted." in result.output
    assert "delete it to cancel the commit." in flat(result.output)
    assert "Commit Message" not in result.output
    assert message_file.read_text() == (
        "feat: add greeting script\n\n- prints hello\n\n" + CANCEL_HINT + GIT_COMMENTS.lstrip()
    )
    assert "greet.sh" in fake_provider.prompts[0]


@pytest.mark.parametrize("source", [["message"], ["template"], ["merge"], ["commit", "HEAD"]])
def test_a_message_git_already_has_is_left_alone(git_repo, message_file, fake_provider, source):
    stage_file(git_repo, "greet.sh")

    result = prepare(message_file, *source)

    assert result.exit_code == 0, result.output
    assert message_file.read_text() == GIT_COMMENTS
    assert fake_provider.prompts == []


def test_nothing_staged_is_quiet(message_file, fake_provider) -> None:
    """`git commit --allow-empty`."""

    result = prepare(message_file)

    assert result.exit_code == 0, result.output
    assert result.output == ""
    assert fake_provider.prompts == []


def test_no_api_key_warns_and_lets_the_commit_go_ahead(git_repo, message_file) -> None:
    stage_file(git_repo, "greet.sh")

    result = prepare(message_file)

    assert result.exit_code == 0, result.output
    assert "! DiffSage could not draft a commit message:" in flat(result.output)
    assert "the commit is not affected." in flat(result.output)
    assert message_file.read_text() == GIT_COMMENTS


def test_an_unusable_ai_reply_warns_and_lets_the_commit_go_ahead(
    git_repo, message_file, fake_provider
) -> None:
    stage_file(git_repo, "greet.sh")
    fake_provider.queue("Sure! I changed some files.", "Sure! Here it is again.")

    result = prepare(message_file)

    assert result.exit_code == 0, result.output
    assert "could not draft a commit message: The first line must look like" in flat(result.output)
    assert message_file.read_text() == GIT_COMMENTS


def test_the_hook_needs_the_message_file() -> None:
    result = runner.invoke(app, ["hooks", "run", "prepare-commit-msg"])

    assert result.exit_code == 0
    assert "needs the commit message file Git passes it. The commit goes ahead." in flat(
        result.output
    )


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai")
def test_git_commit_opens_the_editor_with_the_draft(git_repo, editor_sees) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")

    result = git_commit(git_repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert editor_sees.read_text().startswith("fix(cart): round totals to two decimal places\n")
    assert "# Please enter the commit message" in editor_sees.read_text()
    assert run_git(["log", "-1", "--format=%s"], git_repo).stdout.strip() == (
        "fix(cart): round totals to two decimal places"
    )


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai")
def test_git_commit_with_m_keeps_your_message(git_repo, editor_sees) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")

    result = git_commit(git_repo, "-m", "fix: my own words")

    assert result.returncode == 0, result.stdout + result.stderr
    assert not editor_sees.exists()
    assert run_git(["log", "-1", "--format=%s"], git_repo).stdout.strip() == "fix: my own words"


@posix_shell
@pytest.mark.usefixtures("separate_home")
def test_git_commit_without_an_api_key_opens_an_empty_editor(git_repo, editor_sees) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")

    result = git_commit(git_repo)

    # The editor saw only Git's comments, so Git aborts for an empty message: the
    # hook did not cancel the commit, the missing message did.
    assert "could not draft a commit message" in flat(result.stdout + result.stderr)
    assert "Aborting commit due to empty commit message." in result.stderr
    assert editor_sees.read_text().lstrip().startswith("# Please enter")


# commit-msg: `diffsage hooks run commit-msg <file>`


def check(message_file: Path, text: str):
    message_file.write_text(text)
    return runner.invoke(app, ["hooks", "run", "commit-msg", str(message_file)])


@pytest.mark.parametrize(
    "text",
    [
        "feat(cart): round totals\n\n- two decimals\n" + GIT_COMMENTS,
        "Merge branch 'feature/x'\n",
        "fixup! feat: add x\n",
        "",  # Git aborts an empty message itself, or allows it with --allow-empty-message
        GIT_COMMENTS,
    ],
)
def test_commit_msg_accepts_quietly(message_file, text) -> None:
    result = check(message_file, text)

    assert result.exit_code == 0, result.output
    assert result.output == ""


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("fixed stuff\n", "The first line must look like '<type>[(scope)][!]: <subject>'"),
        ("wip: stuff\n", "'wip' is not a Conventional Commit type."),
        ("feat: add x\nno blank line\n", "Leave a blank line between the first line and the body."),
    ],
)
def test_commit_msg_rejects_with_the_reason(message_file, text, reason) -> None:
    result = check(message_file, text)

    assert result.exit_code == ExitCode.CHECK_FAILED
    output = flat(result.output)
    assert "✗ Commit cancelled: the message does not follow Conventional Commits." in output
    assert reason in output
    assert f"Your message is kept: fix it with git commit -e -F {message_file}" in output


def test_commit_msg_cannot_read_the_file(tmp_path) -> None:
    result = runner.invoke(app, ["hooks", "run", "commit-msg", str(tmp_path / "missing")])

    assert result.exit_code == 0
    assert "! DiffSage's commit-msg hook failed: Cannot read the commit message file" in flat(
        result.output
    )
    assert "The commit goes ahead, unchecked." in flat(result.output)


@pytest.mark.parametrize("hook", ["prepare-commit-msg", "commit-msg"])
def test_a_bug_in_diffsage_never_blocks_the_commit(message_file, monkeypatch, hook) -> None:
    def broken(*_args, **_kwargs):
        raise RuntimeError("a bug")

    monkeypatch.setattr("diffsage.commands.hooks.check_commit_message", broken)
    monkeypatch.setattr("diffsage.commands.hooks.load_run_settings", broken)
    # What Git gives each hook: only its comments before the draft, the message after.
    message_file.write_text(GIT_COMMENTS if hook == "prepare-commit-msg" else "feat: add x\n")

    result = runner.invoke(app, ["hooks", "run", hook, str(message_file)])

    assert result.exit_code == 0, result.output
    assert f"! DiffSage's {hook} hook failed: an unexpected error; details are in" in flat(
        result.output
    )
    assert "The commit goes ahead" in flat(result.output)


def test_a_rule_violation_still_blocks(message_file) -> None:
    """The one failure that stops the commit, even with every other error caught."""

    assert check(message_file, "wip: stuff\n").exit_code == ExitCode.CHECK_FAILED


@pytest.mark.usefixtures("separate_home")
def test_git_commit_rejects_a_bad_message_with_the_reason(git_repo) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")

    before = run_git(["rev-parse", "HEAD"], git_repo).stdout

    rejected = git_commit(git_repo, "-m", "fixed stuff")

    assert rejected.returncode != 0
    assert "Commit cancelled: the message does not follow Conventional Commits." in flat(
        rejected.stderr
    )
    assert "git commit -e -F .git/COMMIT_EDITMSG" in flat(rejected.stderr)
    assert run_git(["rev-parse", "HEAD"], git_repo).stdout == before


@posix_shell
@pytest.mark.usefixtures("separate_home")
def test_the_kept_message_can_be_fixed_as_the_hint_says(git_repo, tmp_path, monkeypatch) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")
    assert git_commit(git_repo, "-m", "fixed rounding").returncode != 0
    assert (git_repo / ".git" / "COMMIT_EDITMSG").read_text().startswith("fixed rounding")

    # The "editor" fixes the first line, as a person would.
    editor = tmp_path / "fix-editor.sh"
    editor.write_text('#!/bin/sh\nsed -i.bak "1s/^fixed/fix: correct/" "$1"\n')
    editor.chmod(0o755)
    monkeypatch.setenv("GIT_EDITOR", str(editor))

    fixed = git_commit(git_repo, "-e", "-F", ".git/COMMIT_EDITMSG")

    assert fixed.returncode == 0, fixed.stdout + fixed.stderr
    assert run_git(["log", "-1", "--format=%s"], git_repo).stdout.strip() == (
        "fix: correct rounding"
    )


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai")
def test_the_draft_passes_the_check(git_repo, editor_sees) -> None:
    """Draft (prepare-commit-msg), editor, check (commit-msg): the whole flow."""

    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")

    result = git_commit(git_repo)

    assert editor_sees.read_text().startswith("fix(cart): round totals")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Commit cancelled" not in result.stderr


@posix_shell
@pytest.mark.usefixtures("separate_home")
def test_a_merge_is_not_blocked(git_repo) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    run_git(["switch", "-c", "feature/x"], git_repo)
    stage_file(git_repo, "x.txt")
    run_git(["commit", "--no-verify", "-m", "feat: add x"], git_repo)
    run_git(["switch", "main"], git_repo)
    stage_file(git_repo, "y.txt")
    run_git(["commit", "--no-verify", "-m", "feat: add y"], git_repo)

    merged = subprocess.run(
        ["git", "merge", "--no-ff", "--no-edit", "feature/x"],
        cwd=git_repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    assert merged.returncode == 0, merged.stdout + merged.stderr
    assert run_git(["log", "-1", "--format=%s"], git_repo).stdout.startswith("Merge branch")


def test_no_cancel_hint_when_git_uses_another_comment_character(
    git_repo, message_file, fake_provider
) -> None:
    """With core.commentChar ";", a "#" line would be committed as message text."""

    run_git(["config", "core.commentChar", ";"], git_repo)
    stage_file(git_repo, "greet.sh")
    fake_provider.queue("feat: add greeting script")

    assert prepare(message_file).exit_code == 0
    assert "DiffSage drafted" not in message_file.read_text()


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai")
def test_deleting_the_draft_cancels_the_commit(git_repo, tmp_path, monkeypatch) -> None:
    """What the hint in the editor promises."""

    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")
    before = run_git(["rev-parse", "HEAD"], git_repo).stdout
    editor = tmp_path / "delete-editor.sh"
    editor.write_text("#!/bin/sh\nsed -i.bak '/^[^#]/d' \"$1\"\n")
    editor.chmod(0o755)
    monkeypatch.setenv("GIT_EDITOR", str(editor))

    result = git_commit(git_repo)

    assert result.returncode != 0
    assert "Aborting commit due to empty commit message." in result.stderr
    assert run_git(["rev-parse", "HEAD"], git_repo).stdout == before


def test_after_the_draft_the_check_shows_the_final_message(message_file) -> None:
    edited = "fix(cart): round totals to cents\n\n" + CANCEL_HINT + GIT_COMMENTS.lstrip()

    result = check(message_file, edited)

    assert result.exit_code == 0, result.output
    assert "✓ Commit message follows Conventional Commits." in result.output
    assert "Commit Message" in result.output
    assert "round totals to cents" in result.output


def test_a_rejected_draft_shows_no_panel(message_file) -> None:
    result = check(message_file, "fixed it\n\n" + CANCEL_HINT)

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert "Commit Message" not in result.output


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai")
def test_git_commit_shows_what_you_committed_after_the_editor(
    git_repo, tmp_path, monkeypatch
) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")
    editor = tmp_path / "change-editor.sh"
    editor.write_text('#!/bin/sh\nsed -i.bak "1s/two decimal places/cents/" "$1"\n')
    editor.chmod(0o755)
    monkeypatch.setenv("GIT_EDITOR", str(editor))

    result = git_commit(git_repo)

    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stderr
    drafted = output.index("✓ Commit message drafted.")
    accepted = output.index("✓ Commit message follows Conventional Commits.")
    assert drafted < accepted
    assert "round totals to cents" in output[accepted:]
    assert "two decimal places" not in output


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai")
def test_git_commit_with_m_shows_no_panel(git_repo) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    stage_file(git_repo, "cart.py")

    result = git_commit(git_repo, "-m", "fix: my own words")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Commit Message" not in result.stderr


def test_pre_commit_s_source_variable_stops_the_draft(
    git_repo, message_file, fake_provider, monkeypatch
) -> None:
    """pre-commit passes only the file; `git commit -m` shows in its variable."""

    monkeypatch.setenv("PRE_COMMIT_COMMIT_MSG_SOURCE", "message")
    stage_file(git_repo, "greet.sh")

    result = prepare(message_file)

    assert result.exit_code == 0, result.output
    assert message_file.read_text() == GIT_COMMENTS
    assert fake_provider.prompts == []


def test_install_points_to_the_hook_manager_setup(git_repo) -> None:
    (git_repo / ".git" / "hooks" / "commit-msg").write_text(
        "#!/usr/bin/env bash\n# File generated by pre-commit: https://pre-commit.com\n"
    )

    result = runner.invoke(app, ["hooks", "install"])

    assert result.exit_code == ExitCode.GIT
    assert (
        "This repository's hooks are managed by pre-commit, which would replace or skip "
        "DiffSage's hooks. Add DiffSage to pre-commit instead: see \"Using DiffSage with "
        'pre-commit" in the README (https://github.com/GunithaR/DiffSage#git-hooks).'
    ) in flat(result.output)


def install_with_python(monkeypatch, python: Path) -> None:
    monkeypatch.setattr("diffsage.commands.wiring.sys.executable", str(python))
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0


def fake_python(tmp_path: Path, exit_code: int) -> Path:
    """A "Python" that fails before DiffSage can run, as a broken install would."""

    python = tmp_path / "broken-python"
    python.write_text(f"#!/bin/sh\necho 'ModuleNotFoundError: diffsage' >&2\nexit {exit_code}\n")
    python.chmod(0o755)
    return python


@posix_shell
def test_a_broken_install_never_blocks_the_commit(git_repo, tmp_path, monkeypatch) -> None:
    install_with_python(monkeypatch, fake_python(tmp_path, 1))
    stage_file(git_repo, "a.txt")

    result = git_commit(git_repo, "-m", "anything at all")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "! DiffSage's commit-msg hook stopped with exit code 1. The commit goes ahead." in (
        result.stderr
    )


@posix_shell
def test_the_script_passes_on_a_rule_violation(git_repo, tmp_path, monkeypatch) -> None:
    install_with_python(monkeypatch, fake_python(tmp_path, ExitCode.CHECK_FAILED))
    stage_file(git_repo, "a.txt")

    result = git_commit(git_repo, "-m", "feat: add a.txt")

    assert result.returncode != 0
    assert "stopped with exit code" not in result.stderr
