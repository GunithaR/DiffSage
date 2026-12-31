import os
from pathlib import Path

import pytest

from diffsage.exceptions import HookConflictError, NotGitRepositoryError
from diffsage.git.client import GitClient
from diffsage.models.hooks import HookAction
from diffsage.parsers.commit_message_parser import has_message_text
from diffsage.services.hook_service import (
    CANCEL_HINT,
    HOOK_MARKER,
    HOOK_NAMES,
    HookService,
    add_draft,
    hook_script,
    lasting_python,
    message_source,
    wants_draft,
    was_drafted,
)
from tests.helpers import run_git

PYTHON = "/opt/python/bin/python3"

posix_paths = pytest.mark.skipif(os.name == "nt", reason="Homebrew is not on Windows")


def service(repo: Path, python: str = PYTHON) -> HookService:
    return HookService(GitClient(repo), python)


def actions(changes) -> dict[str, HookAction]:
    return {change.name: change.action for change in changes}


def hooks(repo: Path) -> Path:
    return repo / ".git" / "hooks"


def test_install_writes_both_hooks(git_repo) -> None:
    changes = service(git_repo).install()

    assert actions(changes) == dict.fromkeys(HOOK_NAMES, HookAction.INSTALLED)

    for name in HOOK_NAMES:
        path = hooks(git_repo) / name
        assert path.read_bytes() == hook_script(name, PYTHON).encode()
        assert b"\r\n" not in path.read_bytes()
        assert path.read_text().startswith("#!/bin/sh\n" + HOOK_MARKER)
        assert f"hooks run {name}" in path.read_text()
        assert [change.path for change in changes if change.name == name] == [path.resolve()]


@pytest.mark.skipif(os.name != "posix", reason="Unix permission bits only")
def test_installed_hooks_are_executable(git_repo) -> None:
    service(git_repo).install()

    for name in HOOK_NAMES:
        assert (hooks(git_repo) / name).stat().st_mode & 0o111 == 0o111


def test_install_follows_core_hooks_path_and_creates_the_folder(git_repo) -> None:
    run_git(["config", "core.hooksPath", ".githooks"], git_repo)

    service(git_repo).install()

    assert sorted(p.name for p in (git_repo / ".githooks").iterdir()) == sorted(HOOK_NAMES)
    assert not (hooks(git_repo) / "commit-msg").exists()


def test_install_from_a_subfolder_uses_the_repository_hooks(git_repo) -> None:
    run_git(["config", "core.hooksPath", ".githooks"], git_repo)
    subfolder = git_repo / "src" / "app"
    subfolder.mkdir(parents=True)

    service(subfolder).install()

    assert (git_repo / ".githooks" / "commit-msg").exists()
    assert not (subfolder / ".githooks").exists()


def test_install_in_a_worktree_uses_the_shared_hooks(git_repo, tmp_path) -> None:
    worktree = tmp_path / "worktree"
    run_git(["worktree", "add", "-b", "feature/x", str(worktree)], git_repo)

    service(worktree).install()

    assert (hooks(git_repo) / "commit-msg").exists()


def test_installing_again_changes_nothing(git_repo) -> None:
    service(git_repo).install()

    assert actions(service(git_repo).install()) == dict.fromkeys(HOOK_NAMES, HookAction.UNCHANGED)


def test_installing_with_another_python_updates_the_hooks(git_repo) -> None:
    service(git_repo).install()

    changes = service(git_repo, "/home/me/.venv/bin/python").install()

    assert actions(changes) == dict.fromkeys(HOOK_NAMES, HookAction.UPDATED)
    assert "/home/me/.venv/bin/python" in (hooks(git_repo) / "commit-msg").read_text()


def test_an_existing_hook_is_kept_and_named_in_the_script(git_repo) -> None:
    existing = hooks(git_repo) / "commit-msg"
    existing.write_text("#!/bin/sh\necho team hook\n")

    changes = actions(service(git_repo).install())

    assert changes == {
        "prepare-commit-msg": HookAction.INSTALLED,
        "commit-msg": HookAction.KEPT_EXISTING,
    }
    assert (hooks(git_repo) / "commit-msg.pre-diffsage").read_text() == (
        "#!/bin/sh\necho team hook\n"
    )
    assert 'kept_hook="$(dirname "$0")/commit-msg.pre-diffsage"' in existing.read_text()


def test_a_hook_that_cannot_be_kept_stops_the_install_before_any_change(git_repo) -> None:
    (hooks(git_repo) / "commit-msg").write_text("#!/bin/sh\necho new team hook\n")
    (hooks(git_repo) / "commit-msg.pre-diffsage").write_text("#!/bin/sh\necho older\n")

    with pytest.raises(HookConflictError) as error:
        service(git_repo).install()

    assert "commit-msg.pre-diffsage already exists" in error.value.message
    assert not (hooks(git_repo) / "prepare-commit-msg").exists()
    assert "new team hook" in (hooks(git_repo) / "commit-msg").read_text()


def test_uninstall_removes_the_hooks(git_repo) -> None:
    service(git_repo).install()

    assert actions(service(git_repo).uninstall()) == dict.fromkeys(HOOK_NAMES, HookAction.REMOVED)
    assert not any((hooks(git_repo) / name).exists() for name in HOOK_NAMES)


def test_uninstall_puts_back_the_kept_hook(git_repo) -> None:
    (hooks(git_repo) / "commit-msg").write_text("#!/bin/sh\necho team hook\n")
    service(git_repo).install()

    changes = actions(service(git_repo).uninstall())

    assert changes["commit-msg"] is HookAction.RESTORED
    assert (hooks(git_repo) / "commit-msg").read_text() == "#!/bin/sh\necho team hook\n"
    assert not (hooks(git_repo) / "commit-msg.pre-diffsage").exists()


def test_uninstall_restores_the_kept_hook_when_diffsages_was_deleted(git_repo) -> None:
    (hooks(git_repo) / "commit-msg").write_text("#!/bin/sh\necho team hook\n")
    service(git_repo).install()
    (hooks(git_repo) / "commit-msg").unlink()

    assert actions(service(git_repo).uninstall())["commit-msg"] is HookAction.RESTORED
    assert (hooks(git_repo) / "commit-msg").exists()


def test_uninstall_leaves_other_hooks_alone(git_repo) -> None:
    (hooks(git_repo) / "commit-msg").write_text("#!/bin/sh\necho team hook\n")

    changes = actions(service(git_repo).uninstall())

    assert changes == {
        "prepare-commit-msg": HookAction.NOT_INSTALLED,
        "commit-msg": HookAction.LEFT_ALONE,
    }
    assert (hooks(git_repo) / "commit-msg").read_text() == "#!/bin/sh\necho team hook\n"


@pytest.mark.parametrize("method", ["install", "uninstall"])
def test_outside_a_repository_is_an_error(isolated_env, method) -> None:
    with pytest.raises(NotGitRepositoryError):
        getattr(service(isolated_env.workdir), method)()


def test_the_python_path_is_quoted_for_the_shell() -> None:
    script = hook_script("commit-msg", "/Users/O'Neil/my venv/bin/python")

    assert "python='/Users/O'\"'\"'Neil/my venv/bin/python'" in script


@pytest.fixture
def homebrew(tmp_path) -> Path:
    """Homebrew's folders with DiffSage 1.8.0 installed: Cellar/, and opt/ linking to it."""

    python = tmp_path / "Cellar" / "diffsage" / "1.8.0" / "libexec" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.touch()
    (tmp_path / "opt").mkdir()

    try:
        (tmp_path / "opt" / "diffsage").symlink_to(tmp_path / "Cellar" / "diffsage" / "1.8.0")
    except OSError:
        pytest.skip("this Windows account may not make symbolic links")

    return tmp_path


@posix_paths
def test_a_homebrew_python_is_named_by_its_lasting_link(homebrew) -> None:
    installed = homebrew / "Cellar" / "diffsage" / "1.8.0" / "libexec" / "bin" / "python"

    assert lasting_python(str(installed)) == str(
        homebrew / "opt" / "diffsage" / "libexec" / "bin" / "python"
    )


@posix_paths
def test_without_homebrews_link_the_path_stays_as_it_is(homebrew) -> None:
    (homebrew / "opt" / "diffsage").unlink()
    installed = str(homebrew / "Cellar" / "diffsage" / "1.8.0" / "libexec" / "bin" / "python")

    assert lasting_python(installed) == installed


@pytest.mark.parametrize(
    "python",
    [
        "/Users/me/.local/pipx/venvs/diffsage/bin/python",
        "/Users/me/code/shop/.venv/bin/python",
        "C:\\Users\\me\\pipx\\venvs\\diffsage\\Scripts\\python.exe",
    ],
)
def test_any_other_python_path_stays_as_it_is(python) -> None:
    assert lasting_python(python) == python


def test_a_windows_python_path_uses_forward_slashes() -> None:
    script = hook_script("commit-msg", "C:/Users/me/pipx/venvs/diffsage/Scripts/python.exe")

    assert "python=C:/Users/me/pipx/venvs/diffsage/Scripts/python.exe" in script


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("", True),
        ("message", False),
        ("template", False),
        ("merge", False),
        ("squash", False),
        ("commit", False),
    ],
)
def test_only_a_plain_git_commit_gets_a_draft(source, expected) -> None:
    assert wants_draft(source) is expected


GIT_COMMENTS = "\n# Please enter the commit message for your changes.\n# On branch main\n"


def test_the_draft_goes_above_gits_comments(tmp_path) -> None:
    message_file = tmp_path / "COMMIT_EDITMSG"
    message_file.write_text(GIT_COMMENTS)

    assert add_draft(message_file, "feat: add x\n\n- detail") is True
    assert message_file.read_text() == "feat: add x\n\n- detail\n" + GIT_COMMENTS


def test_the_draft_keeps_the_verbose_diff(tmp_path) -> None:
    message_file = tmp_path / "COMMIT_EDITMSG"
    verbose = (
        GIT_COMMENTS
        + "# ------------------------ >8 ------------------------\ndiff --git a/x b/x\n"
    )
    message_file.write_text(verbose)

    assert add_draft(message_file, "feat: add x") is True
    assert message_file.read_text() == "feat: add x\n" + verbose


def test_a_message_already_in_the_file_is_kept(tmp_path) -> None:
    message_file = tmp_path / "COMMIT_EDITMSG"
    message_file.write_text("JIRA-12: written by the team's hook\n" + GIT_COMMENTS)

    assert add_draft(message_file, "feat: add x") is False
    assert message_file.read_text().startswith("JIRA-12")


def test_the_cancel_hint_goes_between_the_draft_and_gits_comments(tmp_path) -> None:
    message_file = tmp_path / "COMMIT_EDITMSG"
    message_file.write_text(GIT_COMMENTS)

    add_draft(message_file, "feat: add x", CANCEL_HINT)

    assert message_file.read_text() == "feat: add x\n\n" + CANCEL_HINT + GIT_COMMENTS.lstrip()
    assert has_message_text(CANCEL_HINT) is False


@pytest.mark.parametrize(
    ("settings", "hint"),
    [
        ([], CANCEL_HINT),
        ([("core.commentChar", "#")], CANCEL_HINT),
        ([("core.commentChar", ";")], None),
        ([("core.commentChar", "auto")], None),
        ([("core.commentString", "//")], None),
    ],
)
def test_the_hint_only_when_git_ignores_hash_lines(git_repo, settings, hint) -> None:
    for key, value in settings:
        run_git(["config", key, value], git_repo)

    assert service(git_repo).cancel_hint() == hint


def test_was_drafted_looks_for_the_hint() -> None:
    assert was_drafted("feat: add x\n\n" + CANCEL_HINT + GIT_COMMENTS) is True
    assert was_drafted("feat: add x\n" + GIT_COMMENTS) is False


@pytest.mark.parametrize(
    ("arguments", "environment", "source"),
    [
        (["COMMIT_EDITMSG"], {}, ""),
        (["COMMIT_EDITMSG", "message"], {}, "message"),
        (["COMMIT_EDITMSG", ""], {"PRE_COMMIT_COMMIT_MSG_SOURCE": "message"}, ""),
        # pre-commit passes only the file, and the source in its variable.
        (["COMMIT_EDITMSG"], {"PRE_COMMIT_COMMIT_MSG_SOURCE": "message"}, "message"),
        (["COMMIT_EDITMSG"], {"PRE_COMMIT_COMMIT_MSG_SOURCE": "commit"}, "commit"),
    ],
)
def test_message_source(arguments, environment, source) -> None:
    assert message_source(arguments, environment) == source


@pytest.mark.parametrize(
    ("manager", "script"),
    [
        (
            "pre-commit",
            "#!/usr/bin/env bash\n# File generated by pre-commit: https://pre-commit.com\n",
        ),
        ("lefthook", '#!/bin/sh\ncall_lefthook run "commit-msg" "$@"\n'),
        ("husky", '#!/bin/sh\n. "$(dirname "$0")/_/husky.sh"\n'),
    ],
)
def test_a_hook_manager_stops_the_install(git_repo, manager, script) -> None:
    (hooks(git_repo) / "commit-msg").write_text(script)

    with pytest.raises(HookConflictError) as error:
        service(git_repo).install()

    assert f"managed by {manager}" in error.value.message
    assert f'"Using DiffSage with {manager}"' in error.value.message
    assert not (hooks(git_repo) / "prepare-commit-msg").exists()
    assert (hooks(git_repo) / "commit-msg").read_text() == script


def test_husky_hooks_path_stops_the_install(git_repo) -> None:
    run_git(["config", "core.hooksPath", ".husky/_"], git_repo)

    with pytest.raises(HookConflictError, match="managed by husky"):
        service(git_repo).install()

    assert not (git_repo / ".husky").exists()
