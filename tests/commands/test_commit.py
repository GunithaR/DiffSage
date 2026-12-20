"""Unit tests for the `diffsage commit` command's choices, with its workflow replaced.

The command gets its objects from one place, commands.wiring.commit_workflow, so the
tests replace that function instead of patching each class the command used to build.
"""

from unittest.mock import MagicMock

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.commands.commit import commit
from diffsage.exit_codes import ExitCode
from diffsage.models.commit_policy import DEFAULT_COMMIT_POLICY

runner = CliRunner()


@pytest.fixture
def build_workflow(monkeypatch) -> MagicMock:
    """The replaced commands.wiring.commit_workflow; its return_value is the workflow."""

    build = MagicMock()
    build.return_value.commit_service.generate_commit_message.return_value = (
        "feat: add commit command"
    )
    monkeypatch.setattr("diffsage.commands.commit.load_run_settings", MagicMock())
    monkeypatch.setattr("diffsage.commands.commit.commit_workflow", build)
    return build


@pytest.fixture
def workflow(build_workflow) -> MagicMock:
    return build_workflow.return_value


@pytest.fixture
def view(monkeypatch) -> MagicMock:
    view = MagicMock()
    monkeypatch.setattr("diffsage.commands.commit.CommitView", MagicMock(return_value=view))
    return view


def generate_calls(workflow: MagicMock) -> list:
    return workflow.commit_service.generate_commit_message.call_args_list


@pytest.mark.usefixtures("fake_provider")
def test_commit_exits_when_not_in_git_repository() -> None:
    result = runner.invoke(app, ["commit"])

    assert result.exit_code == ExitCode.GIT
    assert "✗ Not inside a Git repository." in result.output


@pytest.mark.usefixtures("fake_provider", "git_repo")
def test_commit_exits_when_no_staged_diff_found() -> None:
    result = runner.invoke(app, ["commit"])

    assert result.exit_code == ExitCode.GIT
    assert "✗ No staged changes found." in result.output


def test_commit_builds_its_workflow_from_the_run_settings(
    monkeypatch, build_workflow, view
) -> None:
    settings = MagicMock()
    monkeypatch.setattr(
        "diffsage.commands.commit.load_run_settings", MagicMock(return_value=settings)
    )
    view.prompt_action.return_value = "n"

    commit()

    # No [commit] rules in the test's repository: the defaults.
    build_workflow.assert_called_once_with(settings, DEFAULT_COMMIT_POLICY)


def test_commit_calls_git_commit_on_confirmation(workflow, view) -> None:
    view.prompt_action.return_value = "y"

    commit()

    [call] = generate_calls(workflow)
    assert callable(call.kwargs["on_attempt"])
    workflow.git_client.commit.assert_called_once_with("feat: add commit command")


def test_commit_cancels_when_user_declines(workflow, view) -> None:
    view.prompt_action.return_value = "n"

    commit()

    assert len(generate_calls(workflow)) == 1
    workflow.git_client.commit.assert_not_called()
    view.show_cancelled.assert_called_once()


def test_commit_regenerates_when_user_chooses(workflow, view) -> None:
    view.prompt_action.side_effect = ["r", "y"]

    commit()

    assert len(generate_calls(workflow)) == 2
    assert all(callable(call.kwargs["on_attempt"]) for call in generate_calls(workflow))
    workflow.git_client.commit.assert_called_once_with("feat: add commit command")


def test_commit_reprompts_after_invalid_choice(workflow, view) -> None:
    view.prompt_action.side_effect = ["x", "y"]

    commit()

    view.show_invalid_option.assert_called_once()
    assert len(generate_calls(workflow)) == 1
    workflow.git_client.commit.assert_called_once_with("feat: add commit command")


def test_commit_uses_edited_message(workflow, view) -> None:
    workflow.editor.edit.return_value = "feat(commit): edited commit message"
    view.prompt_action.side_effect = ["e", "y"]

    commit()

    workflow.editor.edit.assert_called_once_with("feat: add commit command")
    workflow.git_client.commit.assert_called_once_with("feat(commit): edited commit message")
