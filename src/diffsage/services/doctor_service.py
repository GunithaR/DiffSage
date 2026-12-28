import os
import platform
import stat
import subprocess
from pathlib import Path

from diffsage.config.loader import default_settings, load_settings
from diffsage.config.paths import display_path, get_credentials_path
from diffsage.config.settings import Settings
from diffsage.exceptions import (
    ConfigError,
    CredentialNotFoundError,
    InvalidCredentialError,
    InvalidCredentialsFileError,
)
from diffsage.exit_codes import ExitCode
from diffsage.git.client import GitClient
from diffsage.github.client import GitHubClient
from diffsage.logging.logger import get_logger
from diffsage.models.doctor import CheckStatus, DoctorCheck, DoctorReport
from diffsage.providers.factory import works_without_key
from diffsage.services.credentials_service import API_KEY_ENVIRONMENT_VARIABLE, CredentialService
from diffsage.storage.credentials_repository import CredentialsRepository

logger = get_logger(__name__)

OK, WARNING, ERROR = CheckStatus.OK, CheckStatus.WARNING, CheckStatus.ERROR


def _open_to_others(path: Path) -> bool:
    """True if group or other users can read or write the file (Unix permissions only)."""

    return os.name == "posix" and bool(stat.S_IMODE(path.stat().st_mode) & 0o077)


class DoctorService:
    """Checks that DiffSage can work here, and says how to fix what is missing."""

    def __init__(
        self,
        git_client: GitClient | None = None,
        github_client: GitHubClient | None = None,
        credential_service: CredentialService | None = None,
    ) -> None:
        self._git_client = git_client or GitClient()
        self._github_client = github_client or GitHubClient()
        self._credential_service = credential_service or CredentialService(
            CredentialsRepository(get_credentials_path())
        )

    def _check_git(self) -> DoctorCheck:
        try:
            result = subprocess.run(
                ["git", "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
        except (OSError, subprocess.SubprocessError):
            return DoctorCheck(
                name="Git",
                status=ERROR,
                detail="Git is not installed or cannot be run.",
                fix="Install Git: https://git-scm.com/downloads",
                exit_code=ExitCode.GIT,
            )

        return DoctorCheck(name="Git", status=OK, detail=result.stdout.strip())

    def _check_repository(self) -> DoctorCheck:
        if self._git_client.is_git_repository():
            return DoctorCheck(name="Repository", status=OK, detail="Inside a Git repository.")

        return DoctorCheck(
            name="Repository",
            status=WARNING,
            detail="Not inside a Git repository; diffsage commit and pr need one.",
            fix="Run DiffSage from inside a repository.",
        )

    def _check_configuration(self, error: str | None) -> DoctorCheck:
        if error is None:
            return DoctorCheck(name="Configuration", status=OK, detail="Valid.")

        return DoctorCheck(
            name="Configuration",
            status=ERROR,
            detail=error,
            fix="Fix it with 'diffsage config set' or 'diffsage config unset'.",
            exit_code=ExitCode.CONFIGURATION,
        )

    def _check_api_key(self, settings: Settings) -> DoctorCheck:
        try:
            credential = self._credential_service.resolve_credential(
                settings.provider, settings.credential_profile
            )
        except CredentialNotFoundError as error:
            if works_without_key(settings):
                return DoctorCheck(
                    name="API key",
                    status=OK,
                    detail=f"None stored; {settings.provider} needs one only if your server does.",
                )

            return DoctorCheck(
                name="API key",
                status=ERROR,
                detail=error.message,
                exit_code=ExitCode.CREDENTIALS,
            )
        except (InvalidCredentialError, InvalidCredentialsFileError) as error:
            return DoctorCheck(
                name="API key",
                status=ERROR,
                detail=error.message,
                exit_code=ExitCode.CREDENTIALS,
            )

        if credential.name == API_KEY_ENVIRONMENT_VARIABLE:
            detail = f"From {API_KEY_ENVIRONMENT_VARIABLE}."
        else:
            detail = f"Stored for {credential.provider}, profile '{credential.name}'."

        return DoctorCheck(name="API key", status=OK, detail=detail)

    def _check_credentials_file(self, path: Path, was_open: bool) -> DoctorCheck | None:
        if not path.exists():
            return None

        shown = display_path(path)

        if os.name != "posix":
            detail = f"{shown} is in your user profile, which Windows restricts to you."
            return DoctorCheck(name="Credentials file", status=OK, detail=detail)

        if was_open:
            # Reading the file (the API key check) has already restricted it.
            return DoctorCheck(
                name="Credentials file",
                status=WARNING,
                detail=f"{shown} was readable by other users; DiffSage has now made it "
                "readable only by you.",
                fix="If other people use this computer, replace the API keys stored in it.",
            )

        return DoctorCheck(
            name="Credentials file", status=OK, detail=f"{shown} is readable only by you."
        )

    def _check_github_cli(self) -> DoctorCheck:
        if not self._github_client.is_available():
            return DoctorCheck(
                name="GitHub CLI",
                status=WARNING,
                detail="Not installed; diffsage pr needs it.",
                fix="Install it from https://cli.github.com and run 'gh auth login'.",
            )

        problem = self._github_client.login_problem()

        if problem is not None:
            return DoctorCheck(
                name="GitHub CLI",
                status=WARNING,
                detail=f"Not logged in: {problem}",
                fix="Run 'gh auth login'.",
            )

        return DoctorCheck(name="GitHub CLI", status=OK, detail="Installed and logged in.")

    def run(self) -> DoctorReport:
        logger.info("Running diagnostics.")

        configuration_error = None

        try:
            settings = load_settings()
        except ConfigError as error:
            logger.warning("Configuration could not be loaded: %s", error.message)
            configuration_error = error.message
            settings = default_settings()

        # Looked at before the API key check, which tightens the file's permissions.
        credentials_path = get_credentials_path()
        was_open = credentials_path.exists() and _open_to_others(credentials_path)

        checks = [
            self._check_git(),
            self._check_repository(),
            self._check_configuration(configuration_error),
            self._check_api_key(settings),
            self._check_credentials_file(credentials_path, was_open),
            self._check_github_cli(),
        ]

        return DoctorReport(
            python_version=platform.python_version(),
            virtual_environment=os.getenv("VIRTUAL_ENV") is not None,
            checks=[check for check in checks if check is not None],
            provider=settings.provider,
            max_output_tokens=settings.max_output_tokens,
            max_diff_characters=settings.max_diff_characters,
            timeout=settings.timeout,
            max_retries=settings.max_retries,
            log_level=settings.log_level,
            configuration_error=configuration_error,
        )
