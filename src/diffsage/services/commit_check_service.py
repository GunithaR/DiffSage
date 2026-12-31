"""`diffsage check-commits`: every commit in a range, checked like the commit-msg hook.

For CI, where the pull request's commits are already made: the same rules and the same
check as `diffsage commit --check`, so a commit that passes the hook passes here too.
"""

from dataclasses import replace
from pathlib import Path

from diffsage.exceptions import CommitMessageCheckError, UsageError
from diffsage.git.client import GitClient
from diffsage.logging.logger import get_logger
from diffsage.models.commit_check import CheckedCommit
from diffsage.models.commit_policy import CommitPolicy
from diffsage.parsers.commit_message_parser import check_commit_message
from diffsage.services.commit_range import read_commits

logger = get_logger(__name__)


def check_commits(
    git_client: GitClient, revision_range: str, policy: CommitPolicy
) -> list[CheckedCommit]:
    """Every commit in `revision_range` (base..head), oldest first, with any problem."""

    commits = read_commits(git_client, revision_range)
    checked = []
    # Where the rules came from is said once for the whole check, not in every problem.
    rules = replace(policy, source=None)

    for commit_hash, message in commits:
        subject = message.strip().splitlines()[0] if message.strip() else ""

        try:
            check_commit_message(message, rules)
        except CommitMessageCheckError as error:
            checked.append(CheckedCommit(commit_hash, subject, error.message))
        else:
            checked.append(CheckedCommit(commit_hash, subject))

    logger.info(
        "Checked %d commits in %s: %d break the rules.",
        len(checked),
        revision_range,
        sum(commit.problem is not None for commit in checked),
    )

    return checked


def write_report(path: Path, report: str) -> None:
    """Add `report` to the end of `path`: a job summary may already hold other steps'."""

    try:
        with path.open("a", encoding="utf-8") as file:
            file.write(report)
    except OSError as error:
        raise UsageError(f"Cannot write the report to {path}: {error.strerror}.") from error
