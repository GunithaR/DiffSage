from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import (
    MaxRetriesOverride,
    ModelOverride,
    ProfileOverride,
    ProviderOverride,
    TimeoutOverride,
    command_line_overrides,
)
from diffsage.config.loader import load_settings
from diffsage.config.paths import get_credentials_path
from diffsage.logging.logger import get_logger
from diffsage.services.ai_service import AIService
from diffsage.services.credentials_service import CredentialService
from diffsage.storage.credentials_repository import CredentialsRepository
from diffsage.ui.ask_view import AskView

logger = get_logger(__name__)


@handle_command_errors("ask")
def ask(
    prompt: str,
    provider: ProviderOverride = None,
    model: ModelOverride = None,
    profile: ProfileOverride = None,
    timeout: TimeoutOverride = None,
    max_retries: MaxRetriesOverride = None,
) -> None:
    """Ask the configured AI provider a question"""

    logger.info("Running ask command")
    view = AskView()

    settings = load_settings(
        command_line_overrides(
            provider=provider,
            model=model,
            profile=profile,
            timeout=timeout,
            max_retries=max_retries,
        )
    )

    credential_path = get_credentials_path()
    repository = CredentialsRepository(credential_path)
    credential_service = CredentialService(repository)

    service = AIService(
        settings,
        credential_service,
    )

    response = service.ask(prompt)
    view.show_response(response)
