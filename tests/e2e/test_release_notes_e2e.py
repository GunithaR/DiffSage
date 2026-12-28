"""`diffsage release-notes`: the commits between two tags, grouped with no AI."""

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()


@pytest.fixture
def repo(git_repo):
    run_git(["tag", "v1.0.0"], git_repo)
    return git_repo


def commit(repo, message: str) -> str:
    run_git(["commit", "--allow-empty", "-m", message], repo)
    return run_git(["rev-parse", "HEAD"], repo).stdout.strip()


def notes(revision_range: str = "v1.0.0..HEAD"):
    result = runner.invoke(app, ["release-notes", revision_range])
    assert result.exit_code == 0, result.output
    return result


def test_commits_are_grouped_by_type_with_breaking_changes_first(repo) -> None:
    chore = commit(repo, "chore: tidy")
    fix = commit(repo, "fix(cart): round totals")
    feature = commit(repo, "feat: add checkout")
    breaking = commit(repo, "refactor(api)!: drop v1")

    assert notes().stdout == (
        f"## Breaking changes\n\n- **api:** drop v1 ({breaking[:7]})\n\n"
        f"## Features\n\n- add checkout ({feature[:7]})\n\n"
        f"## Fixes\n\n- **cart:** round totals ({fix[:7]})\n\n"
        f"## Maintenance\n\n- tidy ({chore[:7]})\n"
    )


def test_only_the_commits_in_the_range_are_listed(repo) -> None:
    commit(repo, "feat: in this release")
    run_git(["tag", "v1.1.0"], repo)
    commit(repo, "feat: in the next one")

    output = notes("v1.0.0..v1.1.0").stdout

    assert "in this release" in output
    assert "in the next one" not in output
    assert "Initial Commit" not in output


def test_a_breaking_change_footer_says_what_breaks(repo) -> None:
    done = commit(
        repo,
        "feat(cli): new flags\n\nText.\n\nBREAKING CHANGE: --old is gone,\nuse --new.\nRefs: #7",
    )

    assert notes().stdout == (
        f"## Breaking changes\n\n- **cli:** new flags ({done[:7]})\n  --old is gone, use --new.\n"
    )


def test_changes_to_one_scope_are_listed_together(repo) -> None:
    for message in ("feat(a): one", "feat(b): two", "feat(a): three"):
        commit(repo, message)

    output = notes().stdout

    assert output.index("one") < output.index("three") < output.index("two")


def test_messages_without_a_known_type_are_kept_as_written(repo) -> None:
    commit(repo, "updated stuff")
    commit(repo, "Note: not a type")

    output = notes().stdout

    assert "## Other changes\n\n- updated stuff (" in output
    assert "- Note: not a type (" in output


def test_a_teams_own_type_gets_its_own_section(repo) -> None:
    (repo / ".diffsage.toml").write_text('[commit]\ntypes = ["feat", "hot-fix"]\n')
    commit(repo, "hot-fix: stop the leak")
    commit(repo, "docs: a standard type the team no longer allows")

    output = notes().stdout

    assert "## Hot fix\n\n- stop the leak (" in output
    assert "## Documentation\n\n- a standard type" in output


def test_merge_commits_are_left_out_and_counted(repo) -> None:
    run_git(["switch", "-c", "feature/x"], repo)
    commit(repo, "feat: add x")
    run_git(["switch", "main"], repo)
    run_git(["merge", "--no-ff", "feature/x"], repo)

    result = notes()

    assert "Merge" not in result.stdout
    assert "add x" in result.stdout
    assert "Left out: 1 merge commit." in result.stderr


def test_a_commit_and_its_revert_cancel_out(repo) -> None:
    commit(repo, "feat: stays")
    undone = commit(repo, "feat: undone")
    commit(repo, f'Revert "feat: undone"\n\nThis reverts commit {undone}.')

    result = notes()

    assert "stays" in result.stdout
    assert "undone" not in result.stdout
    assert "2 commits that undo each other" in result.stderr


def test_a_reverted_revert_brings_the_change_back(repo) -> None:
    feature = commit(repo, "feat: back again")
    revert = commit(repo, f'Revert "feat: back again"\n\nThis reverts commit {feature}.')
    commit(repo, f"revert: the revert\n\nThis reverts commit {revert}.")

    assert notes().stdout == f"## Features\n\n- back again ({feature[:7]})\n"


def test_reverting_something_from_an_earlier_release_is_reported(repo) -> None:
    earlier = run_git(["rev-parse", "v1.0.0"], repo).stdout.strip()
    done = commit(repo, f'Revert "feat: old idea"\n\nThis reverts commit {earlier}.')

    assert notes().stdout == f"## Reverts\n\n- feat: old idea ({done[:7]})\n"


def test_a_range_where_everything_was_undone_gives_no_notes(repo) -> None:
    undone = commit(repo, "feat: undone")
    commit(repo, f"revert: undone\n\nThis reverts commit {undone}.")

    assert notes().stdout == ""


@pytest.mark.parametrize(
    ("revision_range", "exit_code", "message"),
    [
        ("v1.0.0", ExitCode.USAGE, "is not a commit range"),
        ("v1.0.0..v9.9.9", ExitCode.GIT, "Cannot read the commits"),
        ("HEAD..v1.0.0", ExitCode.GIT, "Put the older release first"),
    ],
)
def test_a_wrong_range_is_explained(repo, revision_range, exit_code, message) -> None:
    commit(repo, "feat: one")

    result = runner.invoke(app, ["release-notes", revision_range])

    assert result.exit_code == exit_code
    assert message in " ".join(result.output.split())
