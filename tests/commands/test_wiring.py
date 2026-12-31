"""The composition root builds each command's objects and connects them correctly."""

import pytest

from diffsage.commands.wiring import (
    commit_workflow,
    credential_service,
    pull_request_workflow,
    release_overview_service,
)
from diffsage.config.paths import get_credentials_path
from diffsage.exceptions import CredentialNotFoundError
from diffsage.git.client import GitClient
from diffsage.github.client import GitHubClient
from tests.helpers import create_settings


def test_credential_service_reads_the_users_credentials_file(credential) -> None:
    service = credential_service()

    assert service.resolve_credential("gemini") == credential
    assert service._repository._path == get_credentials_path()


@pytest.mark.usefixtures("fake_provider")
def test_commit_workflow_shares_one_git_client() -> None:
    settings = create_settings(max_diff_characters=1234)

    workflow = commit_workflow(settings)
    service = workflow.commit_service

    assert isinstance(workflow.git_client, GitClient)
    assert service._git_client is workflow.git_client
    assert service._git_service._git_client is workflow.git_client
    assert service._max_diff_characters == 1234


@pytest.mark.usefixtures("fake_provider")
def test_pull_request_workflow_shares_its_git_service_and_parser() -> None:
    settings = create_settings(max_diff_characters=1234)

    workflow = pull_request_workflow(settings)
    service = workflow.pull_request_service

    assert service._git_service is workflow.git_service
    assert service._parser is workflow.parser
    assert service._max_diff_characters == 1234
    assert isinstance(workflow.github_service._github_client, GitHubClient)


@pytest.mark.parametrize(
    "build", [commit_workflow, pull_request_workflow, release_overview_service]
)
def test_a_missing_api_key_fails_while_building(build) -> None:
    """Before any Git or GitHub work, so the user fixes the key first."""

    with pytest.raises(CredentialNotFoundError):
        build(create_settings())
