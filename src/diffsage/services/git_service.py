import re
from collections.abc import Callable

from diffsage.exceptions import (
    BaseBranchNotFoundError,
    BranchesDivergedError,
    DetachedHeadError,
    RemoteAheadError,
    RemoteBranchNotFoundError,
    RemoteUnavailableError,
    SameBranchError,
    UnpushedChangesError,
)
from diffsage.git.client import GitClient
from diffsage.logging.logger import get_logger
from diffsage.models.git import CommitContext, PullRequestContext

logger = get_logger(__name__)

PULL_REQUEST_TEMPLATE_NAME = "pull_request_template.md"
# Where GitHub looks for a single pull request template, in this order.
PULL_REQUEST_TEMPLATE_DIRECTORIES = (".github", None, "docs")


WORKFLOWS_DIRECTORY = ".github/workflows"

# A top-level `on:` key; YAML 1.1 also reads an unquoted `on` as `true`.
_TRIGGERS = re.compile(r"""^(?:on|"on"|'on'|true)\s*:(.*)$""")
_PULL_REQUEST = re.compile(r"\bpull_request(?:_target)?\b")
_NAME = re.compile(r"""^name\s*:\s*["']?(.*?)["']?\s*$""")


def _without_comment(line: str) -> str:
    return line.split(" #", 1)[0] if not line.lstrip().startswith("#") else ""


def runs_on_pull_requests(workflow: str) -> bool:
    """Whether a workflow file's `on:` section names pull_request (or
    pull_request_target), written inline (`on: [push, pull_request]`) or as a block.

    A text check rather than a YAML parser: DiffSage needs nothing else from YAML.
    """

    lines = workflow.splitlines()

    for index, line in enumerate(lines):
        match = _TRIGGERS.match(line)

        if match is None:
            continue

        section = [_without_comment(match.group(1))]

        for following in lines[index + 1 :]:
            # The section ends at the next top-level key.
            if following and not following[0].isspace() and not following.startswith("#"):
                break
            section.append(_without_comment(following))

        return bool(_PULL_REQUEST.search("\n".join(section)))

    return False


def workflow_name(workflow: str) -> str | None:
    """The workflow's top-level `name:`, as GitHub shows it."""

    for line in workflow.splitlines():
        match = _NAME.match(line)

        if match is not None and match.group(1):
            return match.group(1)

    return None


def _remote_tracking_ref(branch: str) -> str:
    return f"refs/remotes/origin/{branch}"


class GitService:
    def __init__(self, git_client: GitClient):
        self._git_client = git_client

    def build_commit_context(
        self,
        recent_commit_limit: int = 10,
    ) -> CommitContext:
        return CommitContext(
            branch=self._git_client.current_branch(),
            staged_diff=self._git_client.staged_diff(),
            recent_commits=self._git_client.recent_commits(
                limit=recent_commit_limit,
            ),
        )

    def build_pull_request_context(
        self,
        base_branch: str,
        base_ref: str | None = None,
    ) -> PullRequestContext:
        """Collect what the pull request changes relative to its base.

        `base_ref` is what to compare against (usually origin/<base>, from
        base_comparison_ref); `base_branch` is the name GitHub knows the base by.
        """

        compare_to = base_ref or base_branch
        head_branch = self._git_client.current_branch()
        merge_base = self._git_client.merge_base(
            compare_to,
            head_branch,
        )
        commits = self._git_client.commits_between(
            compare_to,
            head_branch,
        )
        changed_files = self._git_client.changed_files(
            compare_to,
            head_branch,
        )
        diff = self._git_client.branch_diff(
            compare_to,
            head_branch,
        )

        return PullRequestContext(
            current_branch=head_branch,
            base_branch=base_branch,
            merge_base=merge_base,
            commits=commits,
            changed_files=changed_files,
            diff=diff,
        )

    def resolve_base_branch(self, base_branch: str | None = None) -> str:
        """Resolve the base branch for a pull request."""

        current_branch = self._git_client.current_branch()

        if not current_branch:
            raise DetachedHeadError()

        branches = self._git_client.branches()

        def exists(branch: str) -> bool:
            # Cheapest first: a local branch, a remote-tracking branch, then asking origin,
            # so a base that only exists on origin (never checked out) is accepted.
            return (
                branch in branches
                or self._git_client.ref_exists(_remote_tracking_ref(branch))
                or self._git_client.remote_has_branch(branch) is True
            )

        if base_branch is not None:
            if not exists(base_branch):
                raise BaseBranchNotFoundError(
                    f"Base branch '{base_branch}' does not exist locally or on origin."
                )

            resolved_base = base_branch
            how = "given on the command line"

        else:
            default_branch = self._git_client.default_branch()

            if default_branch is not None:
                resolved_base = default_branch
                how = "origin's default branch"
            elif exists("main"):
                resolved_base = "main"
                how = "no default branch known on origin; 'main' exists"
            elif exists("master"):
                resolved_base = "master"
                how = "no default branch known on origin; 'master' exists"
            else:
                raise BaseBranchNotFoundError(
                    "Could not determine a base branch automatically. "
                    "Specify one explicitly with 'diffsage pr <base-branch>'."
                )

        if resolved_base == current_branch:
            raise SameBranchError(
                f"'{current_branch}' is both the current branch and the base branch. Switch to "
                "the branch you want to open a pull request for, or name another base branch: "
                "diffsage pr <base-branch>"
            )

        logger.debug("Base branch: %s (%s).", resolved_base, how)

        return resolved_base

    def base_comparison_ref(
        self,
        base_branch: str,
        on_notice: Callable[[str], None] | None = None,
    ) -> str:
        """Return the ref to compare the pull request against, fetched fresh from origin.

        GitHub compares a pull request with the base branch on origin, not with the local
        copy, which may be out of date. When origin cannot be fetched, the last fetched
        origin/<base> (or, failing that, the local branch) is used with a notice.
        """

        # Fetches every branch of origin, once (see GitClient.remote_heads).
        on_origin = self._git_client.remote_has_branch(base_branch)

        if on_origin is False:
            raise BaseBranchNotFoundError(
                f"Base branch '{base_branch}' does not exist on origin, so GitHub cannot open "
                "a pull request against it. Push it first, or choose another base branch."
            )

        if on_origin:
            logger.debug("Comparing with origin/%s, fetched just now.", base_branch)
            return _remote_tracking_ref(base_branch)

        reason = self._git_client.remote_problem or "origin could not be reached"

        def notify(message: str) -> None:
            if on_notice is not None:
                on_notice(message)

        if self._git_client.ref_exists(_remote_tracking_ref(base_branch)):
            notify(
                f"Could not update origin/{base_branch} ({reason}). Comparing against "
                f"origin/{base_branch} as last fetched, which may be out of date."
            )
            return _remote_tracking_ref(base_branch)

        if base_branch in self._git_client.branches():
            notify(
                f"Could not fetch {base_branch} from origin ({reason}). Comparing against your "
                f"local {base_branch}, which may be out of date."
            )
            return base_branch

        raise BaseBranchNotFoundError(
            f"Could not fetch base branch '{base_branch}' from origin ({reason})."
        )

    def pull_request_template(self, ref: str) -> tuple[str, str] | None:
        """The repository's pull request template at `ref`, as (path, text).

        Looked up like GitHub does: pull_request_template.md in any letter case, in
        .github/, the repository root, then docs/. Read from the base branch, so it
        is the template GitHub itself would show.
        """

        for directory in PULL_REQUEST_TEMPLATE_DIRECTORIES:
            for path in self._git_client.list_files(ref, directory):
                if path.rsplit("/", 1)[-1].lower() != PULL_REQUEST_TEMPLATE_NAME:
                    continue

                text = self._git_client.read_file(ref, path)

                if text is not None and text.strip():
                    return path, text

        return None

    def pull_request_workflows(self, ref: str) -> list[str]:
        """Names of the GitHub Actions workflows at `ref` that run on pull requests.

        Read from the base branch, as GitHub does. Such CI has no result yet when the
        draft is written, because it starts only once the pull request is opened.
        """

        names: list[str] = []

        for path in self._git_client.list_files(ref, WORKFLOWS_DIRECTORY):
            if not path.endswith((".yml", ".yaml")):
                continue

            text = self._git_client.read_file(ref, path)

            if text is not None and runs_on_pull_requests(text):
                names.append(workflow_name(text) or path.rsplit("/", 1)[-1])

        return names

    def update_from_origin(self) -> None:
        """Fetch origin once, so the remote checks that follow need no connection."""

        self._git_client.update_from_origin()

        if self._git_client.remote_problem is None:
            logger.debug("Fetched origin.")
        else:
            logger.debug("Could not fetch origin: %s", self._git_client.remote_problem)

    def current_branch(self) -> str:
        branch = self._git_client.current_branch()

        if not branch:
            raise DetachedHeadError()

        return branch

    def head_commit(self) -> str:
        """The commit checked out: after validate_remote_head, the one pushed to origin."""

        return self._git_client.current_commit()

    def validate_remote_head(self, branch: str) -> None:
        """Ensure the local branch and its copy on origin point at the same commit.

        When they differ, say which side is behind, because the fix differs: push,
        pull, or pull and then push.
        """

        local_head = self._git_client.current_commit()
        remote_head = self._git_client.remote_branch_commit(branch)

        if remote_head is None:
            if self._git_client.remote_has_branch(branch) is None:
                reason = self._git_client.remote_problem
                raise RemoteUnavailableError(
                    f"Could not reach origin to check branch '{branch}'. Check your network "
                    "connection and access to the repository, then try again."
                    + (f" Git said: {reason}" if reason else "")
                )

            raise RemoteBranchNotFoundError(
                f"Branch '{branch}' does not exist on origin. Push it first: "
                f"git push -u origin {branch}"
            )

        if local_head == remote_head:
            logger.debug("origin/%s is at the same commit as your branch.", branch)
            return

        if self._git_client.is_ancestor(remote_head, local_head):
            raise UnpushedChangesError(
                f"Local branch '{branch}' has commits that have not been pushed to origin. "
                "Push them first: git push"
            )

        # Origin's commit was fetched with the rest of origin, so this can tell "behind"
        # from "diverged".
        behind = self._git_client.is_ancestor(local_head, remote_head)

        if behind is False:
            raise BranchesDivergedError(
                f"Local branch '{branch}' and origin/{branch} have diverged: each has commits "
                "the other does not. Combine them first (git pull --rebase, or git pull), "
                "then push: git push"
            )

        raise RemoteAheadError(
            f"origin/{branch} has commits that your local branch does not have. Pull them "
            "first: git pull"
        )
