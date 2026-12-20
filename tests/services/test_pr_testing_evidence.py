"""Testing evidence for pull request drafts, gathered without running anything: the
test files the branch changes, and the CI result GitHub has for the pushed commit."""

import subprocess
from unittest.mock import Mock

import pytest

from diffsage.models.git import PullRequestContext
from diffsage.models.pull_request import CiState, CiStatus
from diffsage.models.pull_request_analysis import PullRequestAnalysis
from diffsage.services.github_service import GitHubService
from diffsage.services.prompt_service import PromptService
from diffsage.services.pull_request_analysis_service import PullRequestAnalysisService

NOT_TESTED = "Not tested yet: add how you tested this before merging."


def run(status: str = "completed", conclusion: str | None = "success", n: int = 1) -> dict:
    return {
        "status": status,
        "conclusion": conclusion,
        "url": f"https://github.com/o/r/actions/runs/{n}",
        "workflowName": f"workflow {n}",
    }


def ci_status(runs):
    client = Mock()
    if isinstance(runs, Exception):
        client.workflow_runs.side_effect = runs
    else:
        client.workflow_runs.return_value = runs
    return GitHubService(client).ci_status("abc123")


@pytest.mark.parametrize(
    ("runs", "expected"),
    [
        ([], CiStatus(CiState.NONE)),
        ([run(n=1), run(n=2)], CiStatus(CiState.PASSED, "https://github.com/o/r/actions/runs/1")),
        (
            [run(n=1), run(conclusion="skipped", n=2), run(conclusion="neutral", n=3)],
            CiStatus(CiState.PASSED, "https://github.com/o/r/actions/runs/1"),
        ),
        (
            [run(n=1), run("in_progress", None, n=2)],
            CiStatus(CiState.RUNNING, "https://github.com/o/r/actions/runs/2"),
        ),
        (
            # A failure is reported even while other runs are still going.
            [run("queued", None, n=1), run(conclusion="failure", n=2)],
            CiStatus(CiState.FAILED, "https://github.com/o/r/actions/runs/2"),
        ),
        (
            [run(conclusion="cancelled", n=4)],
            CiStatus(CiState.FAILED, "https://github.com/o/r/actions/runs/4"),
        ),
    ],
)
def test_the_ci_result_of_the_pushed_commit(runs, expected) -> None:
    assert ci_status(runs) == expected


@pytest.mark.parametrize(
    "error",
    [subprocess.CalledProcessError(1, ["gh"]), FileNotFoundError("gh"), ValueError("bad json")],
)
def test_when_github_cannot_say_the_result_is_unknown(error) -> None:
    assert ci_status(error) is None


def test_the_analysis_lists_the_changed_test_files() -> None:
    context = PullRequestContext(
        current_branch="feature/x",
        base_branch="main",
        merge_base="abc",
        commits=[],
        changed_files=["src/app.py", "tests/test_app.py", "web/cart.spec.ts", "README.md"],
        diff="",
    )

    analysis = PullRequestAnalysisService().analyze(context)

    assert analysis.test_files == ["tests/test_app.py", "web/cart.spec.ts"]


def evidence(test_files: list[str], ci: CiStatus | None) -> str:
    context = PullRequestContext(
        current_branch="feature/x",
        base_branch="main",
        merge_base="abc",
        commits=[],
        changed_files=[],
        diff="",
    )
    prompt = PromptService().build_pull_request_prompt(
        context, PullRequestAnalysis(test_files=test_files), ci_status=ci
    )
    return prompt.split("Testing Evidence:\n", 1)[1].split("\n\n", 1)[0]


@pytest.mark.parametrize(
    ("test_files", "ci", "expected"),
    [
        (
            ["tests/test_app.py", "tests/test_cli.py"],
            CiStatus(CiState.PASSED, "https://ci/1"),
            "Test files changed on this branch: tests/test_app.py, tests/test_cli.py\n"
            "CI result for the pushed commit: passed (https://ci/1).",
        ),
        (
            [],
            CiStatus(CiState.RUNNING, "https://ci/2"),
            "No test files changed on this branch.\n"
            "CI result for the pushed commit: still running (https://ci/2).",
        ),
        (
            [],
            CiStatus(CiState.NONE),
            "No test files changed on this branch.\nCI result for the pushed commit: no CI runs.",
        ),
        (
            [],
            None,
            "No test files changed on this branch.\nCI result for the pushed commit: unknown.",
        ),
    ],
)
def test_the_evidence_in_the_prompt(test_files, ci, expected) -> None:
    assert evidence(test_files, ci) == expected


@pytest.mark.parametrize("template", [None, "## How was it tested?\n"])
def test_the_prompt_says_what_to_write_without_evidence(template) -> None:
    context = PullRequestContext(
        current_branch="x",
        base_branch="main",
        merge_base="a",
        commits=[],
        changed_files=[],
        diff="",
    )

    prompt = PromptService().build_pull_request_prompt(
        context, PullRequestAnalysis(), template=template
    )

    assert f'write exactly: "{NOT_TESTED}"' in " ".join(prompt.split())
    assert "Testing status was not provided" not in prompt
    assert 'Say tests or checks passed only when the CI result is "passed".' in " ".join(
        prompt.split()
    )
