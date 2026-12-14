import os
import stat
from unittest.mock import Mock, patch

import pytest

from diffsage.config.paths import get_credentials_path
from diffsage.exceptions import ConfigError, CredentialNotFoundError, InvalidCredentialsFileError
from diffsage.exit_codes import ExitCode
from diffsage.git.client import GitClient
from diffsage.github.client import GitHubClient
from diffsage.models.credentials import Credential
from diffsage.models.doctor import CheckStatus
from diffsage.services.credentials_service import CredentialService
from diffsage.services.doctor_service import DoctorService
from diffsage.storage.credentials_repository import CredentialsRepository
from tests.helpers import create_settings


def make_service(
    *,
    in_repository: bool = True,
    gh_installed: bool = True,
    gh_login_problem: str | None = None,
    credential: Credential | Exception | None = None,
) -> DoctorService:
    git_client = Mock(spec=GitClient)
    git_client.is_git_repository.return_value = in_repository

    github_client = Mock(spec=GitHubClient)
    github_client.is_available.return_value = gh_installed
    github_client.login_problem.return_value = gh_login_problem

    credential_service = Mock(spec=CredentialService)
    if isinstance(credential, Exception):
        credential_service.resolve_credential.side_effect = credential
    else:
        credential_service.resolve_credential.return_value = credential or Credential(
            "gemini", "default", "key"
        )

    return DoctorService(git_client, github_client, credential_service)


def check(report, name: str):
    return next(item for item in report.checks if item.name == name)


def test_a_healthy_setup_has_no_problems() -> None:
    report = make_service().run()

    assert report.ok is True
    assert report.exit_code == ExitCode.OK
    assert all(item.status is CheckStatus.OK for item in report.checks)


def test_run_reports_loaded_configuration() -> None:
    settings = create_settings(provider="gemini", timeout=90, max_retries=5)

    with patch("diffsage.services.doctor_service.load_settings", return_value=settings):
        report = make_service().run()

    assert check(report, "Configuration").status is CheckStatus.OK
    assert report.configuration_error is None
    assert (report.timeout, report.max_retries) == (90, 5)


def test_run_reports_invalid_configuration_with_defaults() -> None:
    with patch(
        "diffsage.services.doctor_service.load_settings",
        side_effect=ConfigError("Invalid configuration in config.toml: network.timeout"),
    ):
        report = make_service().run()

    configuration = check(report, "Configuration")
    assert configuration.status is CheckStatus.ERROR
    assert configuration.detail == "Invalid configuration in config.toml: network.timeout"
    assert report.exit_code == ExitCode.CONFIGURATION
    assert (report.timeout, report.max_retries) == (30, 3)


def test_a_missing_api_key_is_an_error_that_says_how_to_add_one() -> None:
    missing = CredentialNotFoundError(
        "gemini", hint="Run 'diffsage auth set gemini', or set DIFFSAGE_API_KEY."
    )

    report = make_service(credential=missing).run()

    api_key = check(report, "API key")
    assert api_key.status is CheckStatus.ERROR
    assert "diffsage auth set gemini" in api_key.detail
    assert report.exit_code == ExitCode.CREDENTIALS


def test_a_broken_credentials_file_is_an_api_key_error() -> None:
    report = make_service(credential=InvalidCredentialsFileError("Invalid TOML")).run()

    assert check(report, "API key").status is CheckStatus.ERROR
    assert report.exit_code == ExitCode.CREDENTIALS


def test_the_api_key_from_the_environment_is_named() -> None:
    report = make_service(credential=Credential("gemini", "DIFFSAGE_API_KEY", "key")).run()

    assert check(report, "API key").detail == "From DIFFSAGE_API_KEY."


@pytest.mark.parametrize(
    ("installed", "problem", "status", "fix"),
    [
        (True, None, CheckStatus.OK, None),
        (True, "You are not logged into any GitHub hosts.", CheckStatus.WARNING, "gh auth login"),
        (False, None, CheckStatus.WARNING, "https://cli.github.com"),
    ],
)
def test_github_cli_problems_are_warnings(installed, problem, status, fix) -> None:
    """Only diffsage pr needs the GitHub CLI, so its problems never fail doctor."""

    report = make_service(gh_installed=installed, gh_login_problem=problem).run()

    github = check(report, "GitHub CLI")
    assert github.status is status
    assert (fix is None) or fix in (github.fix or "")
    assert report.exit_code == ExitCode.OK


def test_outside_a_repository_is_a_warning() -> None:
    report = make_service(in_repository=False).run()

    assert check(report, "Repository").status is CheckStatus.WARNING
    assert report.exit_code == ExitCode.OK


def test_the_first_error_decides_the_exit_code() -> None:
    with patch("diffsage.services.doctor_service.load_settings", side_effect=ConfigError("bad")):
        report = make_service(credential=CredentialNotFoundError("gemini")).run()

    assert report.exit_code == ExitCode.CONFIGURATION


@pytest.mark.skipif(os.name != "posix", reason="Unix file permissions")
def test_a_credentials_file_open_to_others_is_reported_and_restricted() -> None:
    path = get_credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[credentials.gemini.default]\napi_key = "abcd1234efgh"\n')
    path.chmod(0o644)
    real_credentials = CredentialService(CredentialsRepository(path))
    service = DoctorService(Mock(spec=GitClient), Mock(spec=GitHubClient), real_credentials)

    report = service.run()

    credentials_file = check(report, "Credentials file")
    assert credentials_file.status is CheckStatus.WARNING
    assert "was readable by other users" in credentials_file.detail
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_no_credentials_file_means_no_credentials_file_check() -> None:
    assert not get_credentials_path().exists()

    report = make_service().run()

    assert "Credentials file" not in [item.name for item in report.checks]
