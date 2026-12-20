"""`diffsage check-commits --summary / --comment-on`: the job summary, and one pull request
comment kept up to date, as the GitHub Action uses them."""

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from diffsage.models.commit_check import CheckedCommit
from diffsage.services.commit_check_report import REPORT_MARKER, markdown_report
from tests.helpers import run_git

runner = CliRunner()


def flat(output: str) -> str:
    return " ".join(output.split())


@pytest.fixture
def branch(git_repo):
    run_git(["switch", "-c", "feature/x"], git_repo)
    return git_repo


def commit(repo, message: str) -> None:
    run_git(["commit", "--allow-empty", "-m", message], repo)


# The report


def test_a_failing_report_lists_what_to_fix() -> None:
    commits = [
        CheckedCommit("a" * 40, "feat: fine"),
        CheckedCommit("b" * 40, "fixed | stuff", "Got: 'fixed | stuff'\nsecond line"),
    ]

    report = markdown_report("main..HEAD", commits, ".diffsage.toml")

    assert report.startswith(REPORT_MARKER + "\n### ✗ 1 of 2 commits break the commit rules\n")
    assert "| `bbbbbbb` | fixed \\| stuff | Got: 'fixed \\| stuff' second line |" in report
    assert "`git rebase -i`" in report
    assert "Rules: `.diffsage.toml`." in report


@pytest.mark.parametrize(
    ("commits", "heading"),
    [
        ([CheckedCommit("a" * 40, "feat: fine")], "### ✓ All 1 commits follow the commit rules"),
        ([], "### ✓ No commits to check in `main..HEAD`"),
    ],
)
def test_a_passing_report(commits, heading) -> None:
    report = markdown_report("main..HEAD", commits, None)

    assert heading in report
    assert "| Commit |" not in report
    assert "Rules: Conventional Commits." in report


# The job summary


def test_the_summary_is_added_after_what_is_there(branch, tmp_path) -> None:
    commit(branch, "fixed stuff")
    summary = tmp_path / "summary.md"
    summary.write_text("## Earlier step\n")

    result = runner.invoke(app, ["check-commits", "main..HEAD", "--summary", str(summary)])

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert summary.read_text().startswith("## Earlier step\n" + REPORT_MARKER)
    assert "fixed stuff" in summary.read_text()


# The pull request comment


def test_a_failing_check_adds_one_comment(branch, fake_gh) -> None:
    commit(branch, "fixed stuff")

    result = runner.invoke(app, ["check-commits", "main..HEAD", "--comment-on", "7"])

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert "The report comment on pull request #7 was added." in flat(result.output)
    [comment] = fake_gh.comments
    assert comment["body"].startswith(REPORT_MARKER) and "fixed stuff" in comment["body"]


def test_the_same_comment_is_updated_on_the_next_push(branch, fake_gh) -> None:
    fake_gh.configure(
        comments=[
            {"id": 1, "body": "Looks good to me"},
            {"id": 2, "body": REPORT_MARKER + "\n### ✗ 1 of 1 commits break the commit rules"},
        ]
    )
    commit(branch, "fix: reworded")

    result = runner.invoke(app, ["check-commits", "main..HEAD", "--comment-on", "7"])

    assert result.exit_code == 0, result.output
    assert "was updated" in result.output
    assert len(fake_gh.comments) == 2
    assert fake_gh.comments[0]["body"] == "Looks good to me"
    assert "### ✓ All 1 commits follow the commit rules" in fake_gh.comments[1]["body"]


def test_a_passing_check_adds_no_comment(branch, fake_gh) -> None:
    commit(branch, "feat: fine")

    result = runner.invoke(app, ["check-commits", "main..HEAD", "--comment-on", "7"])

    assert result.exit_code == 0, result.output
    assert fake_gh.comments == []
    assert "comment" not in result.output


def test_a_comment_that_cannot_be_written_does_not_change_the_result(branch, fake_gh) -> None:
    """A fork's pull request gets a read-only token."""

    fake_gh.configure(api_error="HTTP 403: Resource not accessible by integration")
    commit(branch, "fixed stuff")

    result = runner.invoke(app, ["check-commits", "main..HEAD", "--comment-on", "7"])

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert (
        "! Could not comment on pull request #7: HTTP 403: Resource not accessible by "
        "integration. A pull request from a fork gets a read-only token; the result is in "
        "the job summary."
    ) in flat(result.output)
