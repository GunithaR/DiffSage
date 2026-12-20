"""Unit tests for the `diffsage pr` command's checks and choices, with its workflow replaced.

The command gets its objects from one place, commands.wiring.pull_request_workflow, so
the tests replace that function instead of patching each class the command used to build.
"""

from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exceptions import (
    BaseBranchNotFoundError,
    ConfigError,
    CredentialNotFoundError,
    DetachedHeadError,
    GitHubAuthenticationError,
    GitHubCLIUnavailableError,
    NotGitRepositoryError,
    ProviderError,
    RemoteBranchNotFoundError,
    SameBranchError,
    UnpushedChangesError,
)
from diffsage.exit_codes import ExitCode
from diffsage.models.pull_request import PullRequestDraft
from tests.helpers import assert_error_shown

runner = CliRunner()

PR_URL = "https://github.com/example/repo/pull/42"


def create_pull_request_draft(title: str = "Add pull request generation") -> PullRequestDraft:
    return PullRequestDraft(
        title=title,
        summary="Adds pull request generation.",
        why="Provides structured pull request drafts.",
        changes=["Add pull request generation."],
        testing=["Added unit tests."],
        risks=[],
        reviewer_focus=[],
        breaking_changes=[],
    )


@pytest.fixture
def settings_loader(monkeypatch) -> MagicMock:
    load = MagicMock()
    monkeypatch.setattr("diffsage.commands.pr.load_run_settings", load)
    return load


@pytest.fixture
def build_workflow(monkeypatch, settings_loader) -> MagicMock:  # noqa: ARG001
    """The replaced commands.wiring.pull_request_workflow; its return_value is the workflow."""

    build = MagicMock()
    workflow = build.return_value
    workflow.git_service.resolve_base_branch.return_value = "main"
    workflow.git_service.current_branch.return_value = "feature/pr-generation"
    workflow.github_service.create_pull_request.return_value = PR_URL
    workflow.pull_request_service.generate_draft.return_value = create_pull_request_draft()
    monkeypatch.setattr("diffsage.commands.pr.pull_request_workflow", build)
    return build


@pytest.fixture
def workflow(build_workflow) -> MagicMock:
    return build_workflow.return_value


@pytest.fixture
def view(monkeypatch) -> MagicMock:
    view = MagicMock()
    monkeypatch.setattr("diffsage.commands.pr.PullRequestView", MagicMock(return_value=view))
    return view


def generate_calls(workflow: MagicMock) -> list:
    return workflow.pull_request_service.generate_draft.call_args_list


def assert_generated_against(workflow: MagicMock, base: str) -> None:
    for call in generate_calls(workflow):
        assert call.args == (base,)
        assert callable(call.kwargs["on_attempt"])


def test_pr_builds_its_workflow_from_the_run_settings(
    settings_loader, build_workflow, view
) -> None:
    view.prompt_action.return_value = "n"

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == 0, result.output
    build_workflow.assert_called_once_with(settings_loader.return_value)


def test_pr_generates_and_accepts_draft(workflow, view) -> None:
    view.prompt_action.return_value = "y"

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == 0, result.output
    workflow.git_service.resolve_base_branch.assert_called_once_with(None)
    workflow.git_service.validate_remote_head.assert_called_once_with("feature/pr-generation")
    workflow.github_service.validate.assert_called_once()
    draft = workflow.pull_request_service.generate_draft.return_value
    workflow.github_service.create_pull_request.assert_called_once_with(
        draft=draft,
        base_branch="main",
        head_branch="feature/pr-generation",
    )
    assert len(generate_calls(workflow)) == 1
    assert_generated_against(workflow, "main")
    view.show_generated.assert_called_once_with(draft)
    view.prompt_action.assert_called_once()


def test_pr_uses_explicit_base_branch(workflow, view) -> None:
    workflow.git_service.resolve_base_branch.return_value = "develop"
    view.prompt_action.return_value = "y"

    result = runner.invoke(app, ["pr", "develop"])

    assert result.exit_code == 0, result.output
    workflow.git_service.resolve_base_branch.assert_called_once_with("develop")
    workflow.github_service.create_pull_request.assert_called_once_with(
        draft=workflow.pull_request_service.generate_draft.return_value,
        base_branch="develop",
        head_branch="feature/pr-generation",
    )
    assert_generated_against(workflow, "develop")


def test_pr_edits_draft_as_markdown(workflow, view) -> None:
    workflow.github_service.pull_request_body.return_value = "## Summary\nOld body."
    workflow.editor.edit.return_value = (
        "# Improve pull request generation\n\n## Summary\nNew body.\n"
    )
    view.prompt_action.side_effect = ["e", "y"]

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == 0, result.output
    title = workflow.pull_request_service.generate_draft.return_value.title
    workflow.editor.edit.assert_called_once_with(
        f"# {title}\n\n## Summary\nOld body.\n", suffix=".md"
    )
    assert view.show_generated.call_count == 2
    draft = workflow.github_service.create_pull_request.call_args.kwargs["draft"]
    assert (draft.title, draft.body) == ("Improve pull request generation", "## Summary\nNew body.")


def test_pr_regenerates_draft(workflow, view) -> None:
    second_draft = create_pull_request_draft("Improve PR generation")
    workflow.pull_request_service.generate_draft.side_effect = [
        create_pull_request_draft(),
        second_draft,
    ]
    view.prompt_action.side_effect = ["r", "y"]

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == 0, result.output
    assert len(generate_calls(workflow)) == 2
    assert_generated_against(workflow, "main")
    assert view.show_generated.call_count == 2
    assert workflow.github_service.create_pull_request.call_args.kwargs["draft"] == second_draft


def test_pr_cancels_draft(workflow, view) -> None:
    view.prompt_action.return_value = "n"

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == 0, result.output
    assert_generated_against(workflow, "main")
    view.show_cancelled.assert_called_once()
    workflow.github_service.create_pull_request.assert_not_called()


def test_pr_reprompts_after_invalid_choice(workflow, view) -> None:
    view.prompt_action.side_effect = ["x", "y"]

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == 0, result.output
    assert view.prompt_action.call_count == 2
    view.show_invalid_option.assert_called_once()
    workflow.github_service.create_pull_request.assert_called_once()


def test_an_unreadable_edit_is_kept_for_the_next_edit(workflow, view) -> None:
    workflow.github_service.pull_request_body.return_value = "Body."
    workflow.editor.edit.side_effect = ["No title line here", None]
    view.prompt_action.side_effect = ["e", "e", "n"]

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == 0, result.output
    view.show_error.assert_called_once_with(
        "The first line must be the pull request title, written as '# <title>'."
    )
    second_edit = workflow.editor.edit.call_args_list[1]
    assert second_edit.args[0] == "No title line here"
    view.show_cancelled.assert_called_once()


@pytest.mark.parametrize(
    ("method", "error"),
    [
        ("update_from_origin", NotGitRepositoryError("Not a Git repository.")),
        (
            "resolve_base_branch",
            DetachedHeadError("Cannot generate a pull request from detached HEAD."),
        ),
        ("resolve_base_branch", BaseBranchNotFoundError("Could not determine a base branch.")),
        ("resolve_base_branch", SameBranchError("Current branch and base branch are the same.")),
    ],
    ids=["not-a-repository", "detached-head", "no-base-branch", "base-is-current-branch"],
)
def test_pr_exits_when_the_branch_cannot_be_used(workflow, method, error) -> None:
    getattr(workflow.git_service, method).side_effect = error

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == ExitCode.GIT
    assert_error_shown(result.output, error.message)
    workflow.pull_request_service.generate_draft.assert_not_called()


def test_pr_exits_when_credential_is_missing(build_workflow) -> None:
    build_workflow.side_effect = CredentialNotFoundError("Credential not found.")

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == ExitCode.CREDENTIALS
    assert_error_shown(result.output)


def test_pr_exits_on_provider_error(workflow) -> None:
    workflow.pull_request_service.generate_draft.side_effect = ProviderError(
        "Provider unavailable."
    )

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == ExitCode.AI_PROVIDER
    assert_error_shown(result.output, "Provider unavailable.")
    workflow.github_service.create_pull_request.assert_not_called()


def test_pr_exits_on_configuration_error(settings_loader, build_workflow) -> None:
    settings_loader.side_effect = ConfigError("Invalid configuration.")

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == ExitCode.CONFIGURATION
    assert_error_shown(result.output, "Invalid configuration.")
    build_workflow.assert_not_called()


def test_pr_handles_unexpected_error(build_workflow) -> None:
    build_workflow.side_effect = RuntimeError("Unexpected failure")

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == ExitCode.ERROR
    assert_error_shown(
        result.output,
        "An unexpected error occurred. Please check the log file for more details.",
    )


@pytest.mark.parametrize(
    ("error", "exit_code"),
    [
        (
            GitHubCLIUnavailableError(
                "GitHub CLI is not installed. Install GitHub CLI and try again."
            ),
            ExitCode.GITHUB,
        ),
        (
            GitHubAuthenticationError(
                "GitHub CLI is not authenticated. Run 'gh auth login' and try again."
            ),
            ExitCode.CREDENTIALS,
        ),
    ],
    ids=["gh-not-installed", "gh-not-logged-in"],
)
def test_pr_stops_before_drafting_when_github_cli_cannot_be_used(
    workflow, view, error, exit_code
) -> None:
    view.prompt_action.return_value = "y"
    workflow.github_service.validate.side_effect = error

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == exit_code
    assert_error_shown(result.output, error.message)
    workflow.pull_request_service.generate_draft.assert_not_called()
    workflow.github_service.create_pull_request.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        RemoteBranchNotFoundError(
            "Remote branch 'feature/pr-generation' does not exist on origin."
        ),
        UnpushedChangesError(
            "Local branch 'feature/pr-generation' contains commits "
            "that have not been pushed to origin."
        ),
    ],
    ids=["not-on-origin", "unpushed-commits"],
)
def test_pr_stops_before_github_when_origin_does_not_match(workflow, error) -> None:
    workflow.git_service.validate_remote_head.side_effect = error

    result = runner.invoke(app, ["pr"])

    assert result.exit_code == ExitCode.GIT
    assert_error_shown(result.output, error.message)
    workflow.git_service.validate_remote_head.assert_called_once_with("feature/pr-generation")
    workflow.pull_request_service.generate_draft.assert_not_called()
    workflow.github_service.validate.assert_not_called()
    workflow.github_service.create_pull_request.assert_not_called()
