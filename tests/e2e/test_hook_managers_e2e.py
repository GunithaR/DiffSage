"""The setups for hook managers: .pre-commit-hooks.yaml and the README's pre-commit, husky
and lefthook sections stay in step with DiffSage's hooks, and the ones that can run here
(pre-commit is a dev dependency; husky only runs the files) work in a real `git commit`.

Reads the repository, so CI's quick docs job runs it too."""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from diffsage.services.hook_service import HOOK_NAMES
from tests.helpers import run_git

ROOT = Path(__file__).parent.parent.parent
MANIFEST = ROOT / ".pre-commit-hooks.yaml"
README = (ROOT / "README.md").read_text(encoding="utf-8")

posix_shell = pytest.mark.skipif(os.name == "nt", reason="hook scripts need a POSIX shell")


def manifest() -> list[dict]:
    return yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))


def readme_section(title: str) -> str:
    return README.split(f"## {title}\n", 1)[1].split("\n#", 1)[0]


def code_blocks(section: str, language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)```", section, re.DOTALL)


def test_the_manifest_is_valid_for_pre_commit() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "pre_commit", "validate-manifest", str(MANIFEST)],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_the_manifest_runs_each_hook_at_its_own_stage() -> None:
    hooks = {hook["stages"][0]: hook for hook in manifest()}

    assert set(hooks) == set(HOOK_NAMES)
    for name, hook in hooks.items():
        assert hook["entry"] == f"diffsage hooks run {name}"
        assert hook["stages"] == [name]
        # Otherwise pre-commit hides the draft notice and the committed message.
        assert hook["verbose"] is True


def test_the_readme_pre_commit_setup_uses_the_manifest() -> None:
    config = yaml.safe_load(
        code_blocks(readme_section("Using DiffSage with pre-commit"), "yaml")[0]
    )

    (repo,) = config["repos"]
    assert repo["repo"] == "https://github.com/GunithaR/DiffSage"
    assert [hook["id"] for hook in repo["hooks"]] == [hook["id"] for hook in manifest()]
    assert set(HOOK_NAMES) <= set(config["default_install_hook_types"])


def test_the_readme_husky_setup_passes_every_argument() -> None:
    blocks = code_blocks(readme_section("Using DiffSage with husky"), "sh")

    assert blocks == [
        'diffsage hooks run prepare-commit-msg "$1" "$2" "$3"\n',
        'diffsage hooks run commit-msg "$1"\n',
    ]


def test_the_readme_lefthook_setup_uses_all_arguments_for_the_draft() -> None:
    """lefthook passes a missing {2} as the text "{2}"; {0} drops it instead."""

    config = yaml.safe_load(code_blocks(readme_section("Using DiffSage with lefthook"), "yaml")[0])

    assert config["prepare-commit-msg"]["commands"]["diffsage"]["run"] == (
        "diffsage hooks run prepare-commit-msg {0}"
    )
    assert (
        config["commit-msg"]["commands"]["diffsage"]["run"] == "diffsage hooks run commit-msg {1}"
    )


@pytest.fixture
def diffsage_on_path(monkeypatch) -> None:
    """Hook managers call `diffsage` by name: the one installed with this Python."""

    monkeypatch.setenv(
        "PATH", str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
    )


def commit(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "commit", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8"
    )


def stage(repo: Path, name: str) -> None:
    (repo / name).write_text(f"{name}\n")
    run_git(["add", name], repo)


def assert_drafts_and_checks(repo: Path, editor_sees: Path) -> None:
    stage(repo, "cart.py")
    drafted = commit(repo)

    assert drafted.returncode == 0, drafted.stdout + drafted.stderr
    assert editor_sees.read_text().startswith("fix(cart): round totals to two decimal places")

    editor_sees.unlink()
    stage(repo, "tax.py")
    rejected = commit(repo, "-m", "fixed stuff")
    accepted = commit(repo, "-m", "fix: add tax")

    assert rejected.returncode != 0
    assert "Commit cancelled" in rejected.stdout + rejected.stderr
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
    # -m: no draft, so no editor.
    assert not editor_sees.exists()


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai", "diffsage_on_path")
def test_the_readme_husky_hooks_in_a_real_commit(git_repo, editor_sees) -> None:
    """husky sets core.hooksPath to its folder and runs the files there with sh."""

    hooks = git_repo / ".husky"
    hooks.mkdir()
    for name, block in zip(
        HOOK_NAMES, code_blocks(readme_section("Using DiffSage with husky"), "sh"), strict=True
    ):
        (hooks / name).write_text("#!/bin/sh\n" + block)
        (hooks / name).chmod(0o755)
    run_git(["config", "core.hooksPath", ".husky"], git_repo)

    assert_drafts_and_checks(git_repo, editor_sees)


@posix_shell
@pytest.mark.usefixtures("separate_home", "hook_process_ai", "diffsage_on_path")
def test_pre_commit_with_the_manifest_hooks_in_a_real_commit(git_repo, editor_sees) -> None:
    """The manifest's hooks as a local pre-commit repository, so nothing is downloaded."""

    hooks = [{**hook, "language": "system"} for hook in manifest()]
    config = {
        "default_install_hook_types": list(HOOK_NAMES),
        "repos": [{"repo": "local", "hooks": hooks}],
    }
    (git_repo / ".pre-commit-config.yaml").write_text(yaml.safe_dump(config))
    run_git(["add", ".pre-commit-config.yaml"], git_repo)
    run_git(["commit", "-m", "chore: add pre-commit"], git_repo)
    installed = subprocess.run(
        [sys.executable, "-m", "pre_commit", "install"],
        cwd=git_repo,
        capture_output=True,
        text=True,
    )
    assert installed.returncode == 0, installed.stdout + installed.stderr

    assert_drafts_and_checks(git_repo, editor_sees)
