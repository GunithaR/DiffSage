"""Create AI providers by name: the one place that knows which providers exist."""

from collections.abc import Callable

from diffsage.config.settings import Settings
from diffsage.exceptions.base import ConfigError
from diffsage.exceptions.credentials import CredentialNotFoundError
from diffsage.models.credentials import Credential
from diffsage.providers.base import BaseProvider

# The credential is None only for a provider in OWN_SERVER_PROVIDERS.
ProviderFactory = Callable[[Settings, Credential | None], BaseProvider]


def _gemini(settings: Settings, credential: Credential | None) -> BaseProvider:
    if credential is None:
        raise CredentialNotFoundError("gemini", settings.credential_profile)

    # Imported on first use: the Gemini SDK takes about a third of a second to import,
    # which every command would otherwise pay, including ones that never call the AI.
    from diffsage.providers.gemini_provider import GeminiProvider

    return GeminiProvider(settings, credential)


def _openai_compatible(settings: Settings, credential: Credential | None) -> BaseProvider:
    from diffsage.providers.openai_compatible_provider import OpenAICompatibleProvider

    return OpenAICompatibleProvider(settings, credential)


# Provider name (the `provider` setting) -> factory. Adding a provider means adding a
# module in this package and an entry here; the configuration schema reads the
# supported names from this registry, so nothing outside providers/ changes.
PROVIDERS: dict[str, ProviderFactory] = {
    "gemini": _gemini,
    "openai-compatible": _openai_compatible,
}

# Providers whose server the user runs or chooses. It may need no key, as a model on your
# own computer does not, and `diffsage doctor` checks that it is there.
OWN_SERVER_PROVIDERS = {"openai-compatible"}


def works_without_key(settings: Settings) -> bool:
    """Whether a missing API key is fine. A profile chosen by name must exist: carrying
    on without it would hide a misspelled name behind the server's "unauthorized"."""

    return settings.provider in OWN_SERVER_PROVIDERS and settings.credential_profile == "default"


def create_provider(settings: Settings, credential: Credential | None) -> BaseProvider:
    """Create the configured AI provider."""

    factory = PROVIDERS.get(settings.provider)

    if factory is None:
        raise ConfigError(f"Unsupported provider: {settings.provider}")

    return factory(settings, credential)
