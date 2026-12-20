"""action.yml, DiffSage's GitHub Action: its script run as a pull request job runs it,
on a shallow clone like the one actions/checkout makes.

Reads the repository, so CI's quick docs job runs it too."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.helpers import run_git

ROOT = Path(__file__).parent.parent.parent
ACTION = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
STEPS = {step["name"]: step for step in ACTION["runs"]["steps"]}


def test_the_action_can_be_listed_on_the_marketplace() -> None:
    """Regression: v1.7.0's 169-character description was refused by the Marketplace,
    which takes "less than 125 characters"."""

    assert len(ACTION["description"]) < 125
    assert ACTION["name"] and len(ACTION["name"]) <= 50
    assert ACTION["branding"]["icon"] and ACTION["branding"]["color"]


def test_the_action_installs_its_own_version_of_diffsage() -> None:
    assert ACTION["runs"]["using"] == "composite"
    assert '"$GITHUB_ACTION_PATH"' in STEPS["Install DiffSage"]["run"]


def test_the_action_checks_the_pull_request_commits() -> None:
    step = STEPS["Check commit messages"]

    assert step["env"]["BASE_SHA"] == "${{ github.event.pull_request.base.sha }}"
    assert step["env"]["HEAD_SHA"] == "${{ github.event.pull_request.head.sha }}"
    assert 'diffsage check-commits "$RANGE"' in step["run"]


def test_diffsage_runs_its_own_action_on_its_pull_requests() -> None:
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    job = ci["jobs"]["commit-messages"]

    assert job["if"] == "github.event_name == 'pull_request'"
    assert {"name": "Check every commit of the pull request", "uses": "./"} in job["steps"]
    assert job["permissions"]["pull-requests"] == "write"


@pytest.fixture
def pull_request(tmp_path, git_repo):
    """A pushed pull request branch and a shallow clone of it, as on a CI runner."""

    base = run_git(["rev-parse", "HEAD"], git_repo).stdout.strip()
    run_git(["switch", "-c", "feature/x"], git_repo)
    for message in ("feat: add x", "fixed stuff", "fix: fine"):
        run_git(["commit", "--allow-empty", "-m", message], git_repo)
    head = run_git(["rev-parse", "HEAD"], git_repo).stdout.strip()

    clone = tmp_path / "runner"
    run_git(
        [
            "clone",
            "--quiet",
            "--depth",
            "1",
            "--branch",
            "feature/x",
            git_repo.as_uri(),
            str(clone),
        ],
        tmp_path,
    )
    return clone, base, head


def run_action(clone: Path, **env: str) -> subprocess.CompletedProcess[str]:
    env.setdefault("GITHUB_STEP_SUMMARY", "")
    env.setdefault("PR_NUMBER", "")
    env.setdefault("COMMENT", "true")
    path = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
    return subprocess.run(
        ["bash", "-e", "-c", STEPS["Check commit messages"]["run"]],
        cwd=clone,
        env={**os.environ, "PATH": path, "RANGE": "", **env},
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


@pytest.mark.skipif(os.name == "nt", reason="the runner script is bash")
@pytest.mark.usefixtures("separate_home")
def test_the_action_script_checks_a_shallow_clone(pull_request, tmp_path) -> None:
    clone, base, head = pull_request
    summary = tmp_path / "step-summary.md"
    assert run_git(["rev-parse", "--is-shallow-repository"], clone).stdout.strip() == "true"

    # No PR_NUMBER: no comment, so no real gh is called.
    result = run_action(
        clone, BASE_SHA=base, HEAD_SHA=head, GITHUB_STEP_SUMMARY=str(summary), PR_NUMBER=""
    )

    assert result.returncode == 9, result.stdout + result.stderr
    assert "fixed stuff" in result.stdout
    assert "1 of 3 commits breaks the rules." in " ".join(result.stdout.split())
    assert "### ✗ 1 of 3 commits breaks the commit rules" in summary.read_text()


def test_the_action_comments_with_the_token_it_is_given() -> None:
    step = STEPS["Check commit messages"]

    assert ACTION["inputs"]["comment"]["default"] == "true"
    assert ACTION["inputs"]["token"]["default"] == "${{ github.token }}"
    assert step["env"]["GH_TOKEN"] == "${{ inputs.token }}"
    assert step["env"]["PR_NUMBER"] == "${{ github.event.pull_request.number }}"
    assert '--comment-on "$PR_NUMBER"' in step["run"]


@pytest.mark.skipif(os.name == "nt", reason="the runner script is bash")
@pytest.mark.usefixtures("separate_home")
def test_outside_a_pull_request_the_range_is_needed(pull_request) -> None:
    clone, _, _ = pull_request

    result = run_action(clone, BASE_SHA="", HEAD_SHA="")

    assert result.returncode == 2
    assert "::error::Not a pull request event: set the action's range input" in result.stdout
