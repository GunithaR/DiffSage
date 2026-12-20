"""`diffsage check-commits`: every commit in a range, checked like the commit-msg hook."""

import json

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()


def flat(output: str) -> str:
    return " ".join(output.split())


def commit(repo, message: str) -> str:
    run_git(["commit", "--allow-empty", "-m", message], repo)
    return run_git(["rev-parse", "HEAD"], repo).stdout.strip()


@pytest.fixture
def branch(git_repo):
    run_git(["switch", "-c", "feature/x"], git_repo)
    return git_repo


def test_all_commits_follow_the_rules(branch) -> None:
    commit(branch, "feat: add x")
    commit(branch, "fix(cart): round totals\n\n- Use cents.")

    result = runner.invoke(app, ["check-commits", "main..HEAD"])

    assert result.exit_code == 0, result.output
    assert "✓ All 2 commits follow the rules." in result.output


def test_every_broken_commit_is_listed(branch) -> None:
    commit(branch, "feat: add x")
    first = commit(branch, "fixed stuff")
    commit(branch, "fix: fine")
    second = commit(branch, "wip: more")

    result = runner.invoke(app, ["check-commits", "main..HEAD"])

    output = flat(result.output)
    assert result.exit_code == ExitCode.CHECK_FAILED
    assert f"✗ {first[:7]} fixed stuff" in output
    assert f"✗ {second[:7]} wip: more" in output
    assert "'wip' is not a Conventional Commit type." in output
    assert "✗ 2 of 4 commits break the rules." in output


def test_the_repository_rules_apply(branch) -> None:
    (branch / ".diffsage.toml").write_text('[commit]\nscopes = ["cart"]\n')
    commit(branch, "fix(ui): align")

    result = runner.invoke(app, ["check-commits", "main..HEAD"])

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert "'ui' is not an allowed scope. Use one of: cart." in flat(result.output)
    assert "(rules from .diffsage.toml)" in flat(result.output)


def test_merge_commits_written_by_git_pass(branch) -> None:
    commit(branch, "feat: add x")
    run_git(["switch", "main"], branch)
    commit(branch, "fix: on main")
    run_git(["switch", "feature/x"], branch)
    run_git(["merge", "--no-ff", "--no-edit", "main"], branch)

    result = runner.invoke(app, ["check-commits", "main..HEAD"])

    assert result.exit_code == 0, result.output


def test_json(branch) -> None:
    good = commit(branch, "feat: add x")
    bad = commit(branch, "fixed stuff")

    result = runner.invoke(app, ["check-commits", "main..HEAD", "--json"])

    document = json.loads(result.stdout)
    assert result.exit_code == ExitCode.CHECK_FAILED
    assert (document["ok"], document["checked"], document["range"]) == (False, 2, "main..HEAD")
    assert [failed["commit"] for failed in document["failed"]] == [bad]
    assert good not in result.stdout
    assert document["failed"][0]["subject"] == "fixed stuff"


@pytest.mark.usefixtures("branch")
def test_an_empty_range() -> None:
    result = runner.invoke(app, ["check-commits", "main..HEAD"])

    assert result.exit_code == 0, result.output
    assert "No commits in main..HEAD: nothing to check." in result.output


@pytest.mark.usefixtures("branch")
@pytest.mark.parametrize(
    ("revision_range", "code", "message"),
    [
        ("main", ExitCode.USAGE, "'main' is not a commit range. Give one as <base>..<head>"),
        ("nope..HEAD", ExitCode.GIT, "Cannot read the commits in nope..HEAD"),
    ],
)
def test_a_range_that_cannot_be_read(revision_range, code, message) -> None:
    result = runner.invoke(app, ["check-commits", revision_range])

    assert result.exit_code == code
    assert message in flat(result.output)
