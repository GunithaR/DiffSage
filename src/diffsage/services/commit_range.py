import subprocess

from diffsage.exceptions import GitError, UsageError
from diffsage.git.client import GitClient


def read_commits(git_client: GitClient, revision_range: str) -> list[tuple[str, str]]:
    """(hash, full message) of every commit in `revision_range` (base..head), oldest first."""

    if ".." not in revision_range:
        raise UsageError(
            f"'{revision_range}' is not a commit range. Give one as <base>..<head>, for "
            "example origin/main..HEAD."
        )

    try:
        return git_client.commit_messages(revision_range)
    except subprocess.CalledProcessError as error:
        lines = [line.strip() for line in (error.stderr or "").splitlines() if line.strip()]
        raise GitError(
            f"Cannot read the commits in {revision_range}: "
            f"{lines[-1] if lines else 'git log failed'}. In CI, check out the full history "
            "(actions/checkout with fetch-depth: 0)."
        ) from error
