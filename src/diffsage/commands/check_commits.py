import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import JsonOption
from diffsage.config.policy import load_commit_policy
from diffsage.exit_codes import ExitCode
from diffsage.git.client import GitClient
from diffsage.services.commit_check_service import check_commits as check_commit_range
from diffsage.ui.check_view import CheckView
from diffsage.ui.json_output import emit


@handle_command_errors("check-commits")
def check_commits(
    revision_range: str = typer.Argument(
        ..., metavar="BASE..HEAD", help="The commits to check, such as origin/main..HEAD."
    ),
    json_output: JsonOption = False,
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

    if failed:
        # The commits are listed above (and in the JSON); exit code 9 says "check failed".
        raise typer.Exit(ExitCode.CHECK_FAILED)
