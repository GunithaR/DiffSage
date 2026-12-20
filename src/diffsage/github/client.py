import json
import subprocess
from pathlib import Path
from typing import Any


class GitHubClient:
    """Low-level client for executing GitHub CLI commands."""

    def __init__(self, repo_path: Path | str | None = None) -> None:
        self._repo_path = Path(repo_path) if repo_path else Path.cwd()

    def _run_gh_command(
        self,
        args: list[str],
        input_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Execute a GitHub CLI command and return the completed process.

        gh reads and writes UTF-8; setting it explicitly stops Windows from decoding
        its output with the system code page (cp1252), which garbles non-ASCII text.
        """

        return subprocess.run(
            ["gh", *args],
            cwd=self._repo_path,
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )

    def is_available(self) -> bool:
        """Return True if the GitHub CLI is installed."""

        try:
            self._run_gh_command(["--version"])
            return True
        except FileNotFoundError:
            return False

    def login_problem(self) -> str | None:
        """None if gh is logged in to GitHub, otherwise gh's own explanation.

        Used only by `diffsage doctor`; `diffsage pr` learns about a missing login from
        the request it has to make anyway.
        """

        try:
            self._run_gh_command(["auth", "status"])
        except subprocess.CalledProcessError as error:
            lines = [line.strip() for line in (error.stderr or "").splitlines() if line.strip()]
            return lines[-1] if lines else f"gh exited with status {error.returncode}."

        return None

    def open_pull_request_url(self, head_branch: str, base_branch: str) -> str | None:
        """URL of the open pull request from `head_branch` into `base_branch`, if any."""

        result = self._run_gh_command(
            [
                "pr",
                "list",
                "--head",
                head_branch,
                "--base",
                base_branch,
                "--state",
                "open",
                "--json",
                "number,url",
                "--limit",
                "1",
            ]
        )
        pull_requests = json.loads(result.stdout or "[]")

        if isinstance(pull_requests, list) and pull_requests:
            url = pull_requests[0].get("url") if isinstance(pull_requests[0], dict) else None
            return url if isinstance(url, str) else None

        return None

    def workflow_runs(self, commit: str) -> list[dict[str, Any]]:
        """GitHub Actions runs for `commit`, newest first."""

        result = self._run_gh_command(
            [
                "run",
                "list",
                "--commit",
                commit,
                "--json",
                "status,conclusion,url,workflowName",
                "--limit",
                "50",
            ]
        )
        runs = json.loads(result.stdout or "[]")

        return [run for run in runs if isinstance(run, dict)] if isinstance(runs, list) else []

    def pull_request_comments(self, number: int) -> list[dict[str, Any]]:
        """Every comment on pull request `number` of the current repository."""

        # {owner}/{repo} is filled in by gh from the repository (or GH_REPO in Actions).
        result = self._run_gh_command(
            ["api", f"repos/{{owner}}/{{repo}}/issues/{number}/comments", "--paginate", "--slurp"]
        )
        pages = json.loads(result.stdout or "[]")

        return [
            comment
            for page in pages
            if isinstance(page, list)
            for comment in page
            if isinstance(comment, dict)
        ]

    def add_pull_request_comment(self, number: int, body: str) -> None:
        self._run_gh_command(
            [
                "api",
                "--method",
                "POST",
                f"repos/{{owner}}/{{repo}}/issues/{number}/comments",
                "-F",
                "body=@-",
            ],
            input_text=body,
        )

    def update_comment(self, comment_id: int, body: str) -> None:
        self._run_gh_command(
            [
                "api",
                "--method",
                "PATCH",
                f"repos/{{owner}}/{{repo}}/issues/comments/{comment_id}",
                "-F",
                "body=@-",
            ],
            input_text=body,
        )

    def create_pull_request(
        self,
        title: str,
        body: str,
        base_branch: str,
        head_branch: str,
    ) -> str:
        result = self._run_gh_command(
            [
                "pr",
                "create",
                "--base",
                base_branch,
                "--head",
                head_branch,
                "--title",
                title,
                # The body goes through stdin rather than the command line, which on
                # Windows is limited to 32,767 characters.
                "--body-file",
                "-",
            ],
            input_text=body,
        )

        return result.stdout.strip()
