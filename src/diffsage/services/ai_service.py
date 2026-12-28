import random
import time
from collections.abc import Callable
from typing import Any

from diffsage.config.settings import Settings
from diffsage.exceptions import (
    CredentialNotFoundError,
    ProviderUnavailableError,
    RateLimitError,
)
from diffsage.logging.logger import get_logger
from diffsage.models.credentials import Credential
from diffsage.models.provider import ProviderRequest, ProviderResponse
from diffsage.providers.base import BaseProvider
from diffsage.providers.factory import create_provider, works_without_key
from diffsage.services.credentials_service import (
    API_KEY_ENVIRONMENT_VARIABLE,
    CredentialService,
)

logger = get_logger(__name__)

# Longest wait between attempts when the provider does not say how long to wait.
MAX_BACKOFF_SECONDS = 30
# A provider asking for a longer wait than this (typically a used-up daily quota) is not
# retried: the command fails at once with the provider's suggested wait instead of hanging.
MAX_SUGGESTED_WAIT_SECONDS = 60


def _count(tokens: int | None) -> str:
    return f"{tokens:,}" if tokens is not None else "unreported"


class AIService:
    """Coordinates AI provider interactions."""

    def __init__(
        self,
        settings: Settings,
        credential_service: CredentialService,
        provider: BaseProvider | None = None,
    ) -> None:
        self._settings = settings

        if provider is not None:
            self._provider = provider
        else:
            credential: Credential | None

            try:
                credential = credential_service.resolve_credential(
                    settings.provider, settings.credential_profile
                )
            except CredentialNotFoundError:
                if not works_without_key(settings):
                    raise

                credential = None

            if credential is None:
                logger.debug("API key: none stored; %s can work without one.", settings.provider)
            elif credential.name == API_KEY_ENVIRONMENT_VARIABLE:
                logger.debug("API key: from %s.", API_KEY_ENVIRONMENT_VARIABLE)
            else:
                logger.debug(
                    "API key: stored profile '%s' for %s.", credential.name, credential.provider
                )

            self._provider = create_provider(settings, credential)

    def _ask_once(
        self, prompt: str, response_schema: dict[str, Any] | None = None
    ) -> ProviderResponse:
        request = ProviderRequest(
            prompt=prompt,
            model=self._settings.ai_model,
            temperature=0.2,
            max_tokens=self._settings.max_output_tokens,
            response_schema=response_schema,
        )

        return self._provider.generate(request)

    def _backoff_delay(self, attempt: int) -> float:
        """Exponential backoff (1s, 2s, 4s, ... up to MAX_BACKOFF_SECONDS) with jitter.

        The delay is picked at random between half and all of the step, so several
        clients that failed together do not all retry at the same moment.
        """

        step = min(2**attempt, MAX_BACKOFF_SECONDS)
        return random.uniform(step / 2, step)

    def _retry_delay(self, attempt: int, error: Exception) -> float | None:
        """Seconds to wait before the next attempt, or None if retrying is pointless."""

        if isinstance(error, RateLimitError) and error.retry_after is not None:
            if error.retry_after > MAX_SUGGESTED_WAIT_SECONDS:
                return None

            return error.retry_after

        return self._backoff_delay(attempt)

    def ask(
        self,
        prompt: str,
        on_attempt: Callable[[int, int], None] | None = None,
        response_schema: dict[str, Any] | None = None,
    ) -> ProviderResponse:
        """Send `prompt` to the provider, retrying outages and rate limits.

        `response_schema` (a JSON Schema) asks for a reply in that JSON shape.
        """

        total_attempts = self._settings.max_retries + 1
        attempt = 0

        # Sizes only: the prompt holds the diff, which is never logged.
        logger.debug(
            "AI request: %s, prompt %s characters (about %s tokens), output limit %d tokens%s.",
            self._settings.ai_model,
            f"{len(prompt):,}",
            f"{len(prompt) // 4:,}",
            self._settings.max_output_tokens,
            ", JSON reply" if response_schema is not None else "",
        )

        # Every pass returns, raises, or sleeps and tries again; `while True` lets type
        # checkers see that the method never falls off the end without a response.
        while True:
            attempt_number = attempt + 1

            if on_attempt is not None:
                on_attempt(attempt_number, total_attempts)

            try:
                response = self._ask_once(prompt, response_schema)

            except (ProviderUnavailableError, RateLimitError) as error:
                delay = self._retry_delay(attempt, error)

                if attempt_number >= total_attempts or delay is None:
                    logger.debug(
                        "Attempt %d/%d failed (%s); not retrying.",
                        attempt_number,
                        total_attempts,
                        type(error).__name__,
                    )
                    raise

                logger.debug(
                    "Attempt %d/%d failed (%s); retrying in %.1f s.",
                    attempt_number,
                    total_attempts,
                    type(error).__name__,
                    delay,
                )
                time.sleep(delay)
                attempt += 1
                continue

            logger.debug(
                "AI reply: attempt %d/%d, %s ms, %s input tokens, %s output tokens, "
                "finish reason %s.",
                attempt_number,
                total_attempts,
                f"{response.latency_ms:,}",
                _count(response.input_tokens),
                _count(response.output_tokens),
                response.finish_reason or "not reported",
            )
            return response
