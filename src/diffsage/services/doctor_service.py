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
    DiffSageError,
    InvalidCredentialError,
    InvalidCredentialsFileError,
)
from diffsage.exit_codes import ExitCode
from diffsage.git.client import GitClient
from diffsage.github.client import GitHubClient
from diffsage.logging.logger import get_logger
from diffsage.models.doctor import CheckStatus, DoctorCheck, DoctorReport
from diffsage.providers.factory import OWN_SERVER_PROVIDERS, create_provider
from diffsage.services.credentials_service import (
    API_KEY_ENVIRONMENT_VARIABLE,
    CredentialService,
    credential_for,
)
from diffsage.storage.credentials_repository import CredentialsRepository

logger = get_logger(__name__)

OK, WARNING, ERROR = CheckStatus.OK, CheckStatus.WARNING, CheckStatus.ERROR

# A gateway can offer hundreds of models.
MAX_MODELS_SHOWN = 5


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
            credential = credential_for(settings, self._credential_service)
        except CredentialNotFoundError as error:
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

        if credential is None:
            detail = f"None stored; {settings.provider} needs one only if your server does."
        elif credential.name == API_KEY_ENVIRONMENT_VARIABLE:
            detail = f"From {API_KEY_ENVIRONMENT_VARIABLE}."
        else:
            detail = f"Stored for {credential.provider}, profile '{credential.name}'."

        return DoctorCheck(name="API key", status=OK, detail=detail)

    def _check_ai_server(self, settings: Settings) -> DoctorCheck | None:
        """For a server the user runs or chooses: is it there, and has it the model?"""

        if settings.provider not in OWN_SERVER_PROVIDERS:
            return None

        def result(
            status: CheckStatus,
            detail: str,
            fix: str | None = None,
            exit_code: int = ExitCode.ERROR,
        ) -> DoctorCheck:
            return DoctorCheck(
                name="AI server", status=status, detail=detail, fix=fix, exit_code=exit_code
            )

        try:
            credential = credential_for(settings, self._credential_service)
        except DiffSageError:
            return None  # the API key check has said what is wrong

        try:
            server = create_provider(settings, credential).server_status()
        except DiffSageError as error:
            return result(ERROR, error.message, exit_code=error.exit_code)

        if server is None:
            return None

        # A company gateway may hide its models or list them by other names than it takes;
        # a server on this computer has no reason to, so there it is a real problem.
        problem = ERROR if server.on_this_computer else WARNING

        if server.models is None:
            return result(
                problem,
                f"{server.url} answers, but does not list its models as OpenAI's API does.",
                "Check the address; it usually ends in /v1: diffsage config set base_url <url>",
                ExitCode.AI_PROVIDER,
            )

        model = settings.ai_model

        # Ollama adds ":latest" to a model pulled without a tag.
        if model in server.models or f"{model}:latest" in server.models:
            return result(OK, f"{server.url} answers and has the model '{model}'.")

        listed = ", ".join(server.models[:MAX_MODELS_SHOWN])
        more = len(server.models) - MAX_MODELS_SHOWN
        listed += f" and {more} more" if more > 0 else ""

        return result(
            problem,
            f"{server.url} answers, but does not list the model '{model}'. "
            + (f"It has: {listed}." if listed else "It has no models yet."),
            "Choose one with 'diffsage config set model <name>', or download it first "
            "(for Ollama: ollama pull <name>).",
            ExitCode.AI_PROVIDER,
        )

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
            self._check_ai_server(settings),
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
