import subprocess
from typing import Any

from diffsage.exceptions import (
    GitHubAuthenticationError,
    GitHubCLIUnavailableError,
    GitHubError,
    PullRequestExistsError,
)
from diffsage.github.client import GitHubClient
from diffsage.logging.logger import get_logger
from diffsage.models.pull_request import CiState, CiStatus, PullRequestDraft

logger = get_logger(__name__)

GH_AUTHENTICATION_REQUIRED = 4

# Run conclusions that mean the commit did not pass; "skipped" and "neutral" do not.
_FAILED_CONCLUSIONS = {"failure", "cancelled", "timed_out", "startup_failure", "action_required"}


class GitHubService:
    def __init__(self, github_client: GitHubClient) -> None:
        self._github_client = github_client

    def _build_list_section(
        self,
        title: str,
        values: list[str],
    ) -> str:
        if not values:
            values = ["None."]

        items = "\n".join(f"- {value}" for value in values)

        return f"## {title}\n{items}"

    def pull_request_body(self, draft: PullRequestDraft) -> str:
        """The Markdown body posted to GitHub for `draft`."""

        if draft.body is not None:
            return draft.body

        sections = [
            f"## Summary\n{draft.summary}",
            f"## Why\n{draft.why}",
            self._build_list_section("Changes", draft.changes),
            self._build_list_section("Testing", draft.testing),
            self._build_list_section("Risks", draft.risks),
            self._build_list_section(
                "Reviewer Focus",
                draft.reviewer_focus,
            ),
            self._build_list_section(
                "Breaking Changes",
                draft.breaking_changes,
            ),
        ]

        return "\n\n".join(sections)

    def ci_status(self, commit: str) -> CiStatus | None:
        """The CI result for the pushed commit, or None when GitHub cannot say (gh failed,
        or the repository is not on GitHub). Never a reason to stop: it is evidence for
        the draft, not a check."""

        try:
            runs = self._github_client.workflow_runs(commit)
        except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as error:
            logger.warning("Could not read the CI runs of %s: %s", commit[:12], error)
            return None

        if not runs:
            return CiStatus(CiState.NONE)

        def url(run: dict[str, Any]) -> str | None:
            value = run.get("url")
            return value if isinstance(value, str) else None

        failed = [run for run in runs if run.get("conclusion") in _FAILED_CONCLUSIONS]
        running = [run for run in runs if run.get("status") != "completed"]

        if failed:
            return CiStatus(CiState.FAILED, url(failed[0]))
        if running:
            return CiStatus(CiState.RUNNING, url(running[0]))

        return CiStatus(CiState.PASSED, url(runs[0]))

    def keep_report_comment(self, number: int, report: str, marker: str, failed: bool) -> str:
        """Keep one report comment on pull request `number`: update the one marked with
        `marker`, or add one when the check failed. Returns what was done: "updated",
        "added" or "none" (passing, and no earlier comment to correct)."""

        try:
            existing = next(
                (
                    comment
                    for comment in self._github_client.pull_request_comments(number)
                    if str(comment.get("body", "")).startswith(marker)
                ),
                None,
            )

            if existing is not None:
                self._github_client.update_comment(int(existing["id"]), report)
                return "updated"

            if failed:
                self._github_client.add_pull_request_comment(number, report)
                return "added"

            return "none"

        except subprocess.CalledProcessError as error:
            lines = [line.strip() for line in (error.stderr or "").splitlines() if line.strip()]
            raise GitHubError(
                f"Could not comment on pull request #{number}: "
                f"{lines[-1] if lines else 'gh failed'}. A pull request from a fork gets a "
                "read-only token; the result is in the job summary."
            ) from error
        except FileNotFoundError as error:
            raise GitHubCLIUnavailableError(
                "GitHub CLI is not installed, so the pull request comment was not written."
            ) from error

    def validate(self) -> None:
        """Validate that the GitHub CLI is installed.

        Whether it is logged in is checked by ensure_no_open_pull_request, whose request
        needs a login anyway; that saves a separate network call (`gh auth status`).
        """

        if not self._github_client.is_available():
            raise GitHubCLIUnavailableError(
                "GitHub CLI is not installed. Install it and try again."
            )

        logger.debug("GitHub CLI (gh) is installed.")

    def ensure_no_open_pull_request(self, head_branch: str, base_branch: str) -> None:
        """Stop before drafting if gh is not logged in, or if the branch already has an
        open pull request.

        GitHub allows one open pull request per branch pair, so a new draft could
        never be created. If the check fails for another reason, carry on:
        `gh pr create` still reports any problem at the end.
        """

        try:
            url = self._github_client.open_pull_request_url(head_branch, base_branch)
        except subprocess.CalledProcessError as error:
            # gh exits with 4 when a command needs a login it does not have.
            if error.returncode == GH_AUTHENTICATION_REQUIRED:
                raise GitHubAuthenticationError(
                    "GitHub CLI is not authenticated. Run 'gh auth login' and try again."
                ) from error

            logger.warning("Could not check for an open pull request: %s", error)
            return
        except ValueError as error:
            logger.warning("Could not check for an open pull request: %s", error)
            return

        if not url:
            logger.debug(
                "GitHub: logged in; no open pull request from %s into %s.",
                head_branch,
                base_branch,
            )

        if url:
            raise PullRequestExistsError(
                f"A pull request from '{head_branch}' into '{base_branch}' is already open: {url}"
            )

    def create_pull_request(
        self,
        draft: PullRequestDraft,
        base_branch: str,
        head_branch: str,
    ) -> str:
        """Create a GitHub pull request from a generated draft."""

        body = self.pull_request_body(draft)

        try:
            return self._github_client.create_pull_request(
                title=draft.title,
                body=body,
                base_branch=base_branch,
                head_branch=head_branch,
            )
        except subprocess.CalledProcessError as error:
            details = (error.stderr or "").strip()

            if not details:
                details = f"gh exited with status {error.returncode}."

            raise GitHubError(f"GitHub CLI could not create the pull request: {details}") from error
