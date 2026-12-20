from pathlib import Path
from typing import Annotated

import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import JsonOption
from diffsage.config.policy import load_commit_policy
from diffsage.exceptions import GitHubError
from diffsage.exit_codes import ExitCode
from diffsage.git.client import GitClient
from diffsage.github.client import GitHubClient
from diffsage.services.commit_check_report import REPORT_MARKER, markdown_report
from diffsage.services.commit_check_service import check_commits as check_commit_range
from diffsage.services.commit_check_service import write_report
from diffsage.services.github_service import GitHubService
from diffsage.ui.check_view import CheckView
from diffsage.ui.json_output import emit

SummaryOption = Annotated[
    Path | None,
    typer.Option(
        "--summary",
        metavar="FILE",
        help="Also add a Markdown report to FILE, such as $GITHUB_STEP_SUMMARY.",
    ),
]


CommentOption = Annotated[
    int | None,
    typer.Option(
        "--comment-on",
        metavar="PR",
        help="Keep one comment with the report on pull request PR (needs gh), updated on "
        "each run; added only when a commit breaks the rules.",
    ),
]


@handle_command_errors("check-commits")
def check_commits(
    revision_range: str = typer.Argument(
        ..., metavar="BASE..HEAD", help="The commits to check, such as origin/main..HEAD."
    ),
    json_output: JsonOption = False,
    summary: SummaryOption = None,
    comment_on: CommentOption = None,
) -> None:
    """Check every commit in a range against the repository's commit rules, without the AI.

    For CI: run it on a pull request's commits. Exit code 9 when any commit breaks the
    rules; every one of them is listed.
    """

    policy = load_commit_policy()
    commits = check_commit_range(GitClient(), revision_range, policy)
    failed = [commit for commit in commits if commit.problem is not None]

    if json_output:
        emit(
            {
                "ok": not failed,
                "range": revision_range,
                "rules": policy.source,
                "checked": len(commits),
                "failed": [
                    {"commit": commit.hash, "subject": commit.subject, "problem": commit.problem}
                    for commit in failed
                ],
            }
        )

    CheckView().show_results(revision_range, commits, policy.source)

    report = markdown_report(revision_range, commits, policy.source)

    if summary is not None:
        write_report(summary, report)

    if comment_on is not None:
        # The check's result stands whatever happens to the comment: a fork's pull
        # request cannot be commented on, and that is no reason to fail the check.
        try:
            done = GitHubService(GitHubClient()).keep_report_comment(
                comment_on, report, REPORT_MARKER, failed=bool(failed)
            )
        except GitHubError as error:
            CheckView().show_warning(error.message)
        else:
            CheckView().show_comment(comment_on, done)

    if failed:
        # The commits are listed above (and in the JSON); exit code 9 says "check failed".
        raise typer.Exit(ExitCode.CHECK_FAILED)
