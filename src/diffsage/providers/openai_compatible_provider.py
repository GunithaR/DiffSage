"""Any server that speaks OpenAI's chat completions API: a local model (Ollama, LM
Studio), a self-hosted server (vLLM) or a company gateway (LiteLLM, Azure OpenAI).

Plain HTTP rather than the OpenAI SDK: DiffSage needs one request, and the SDK would add
a dependency, and retries of its own on top of AIService's.
"""

import ipaddress
import math
import re
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from diffsage.config.settings import Settings
from diffsage.exceptions import (
    AuthenticationError,
    ConfigError,
    ContentBlockedError,
    EmptyResponseError,
    InvalidRequestError,
    ModelNotFoundError,
    ProviderError,
    ProviderUnavailableError,
    RateLimitError,
    ResponseTruncatedError,
)
from diffsage.logging.logger import get_logger
from diffsage.models.credentials import Credential
from diffsage.models.provider import ProviderRequest, ProviderResponse, ServerStatus
from diffsage.providers.base import BaseProvider

logger = get_logger(__name__)

# Longest part of a server's own error text that is shown.
MAX_SERVER_MESSAGE = 300

# Listing the models needs no model to load, so it is never slow for a good reason.
STATUS_TIMEOUT_SECONDS = 10

# Some servers leave a reasoning model's thinking in the reply instead of removing it.
_THINKING = re.compile(r"^\s*<think>.*?</think>", re.DOTALL)


def _is_this_computer(url: str) -> bool:
    host = urlsplit(url).hostname or ""

    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host == "localhost"


def _json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}

    return body if isinstance(body, dict) else {}


def _error_fields(response: httpx.Response) -> dict[str, Any]:
    """The error a server sent: {"error": {"message": ...}} as OpenAI does,
    {"error": "..."}, or the fields at the top level."""

    body = _json_object(response)
    error = body.get("error", body)

    return error if isinstance(error, dict) else {"message": error}


def _server_message(error: dict[str, Any]) -> str:
    """The server's explanation, as the end of a sentence: ": <explanation>." or "."."""

    message = error.get("message")

    if not isinstance(message, str) or not message.strip():
        return "."

    message = " ".join(message.split())

    if len(message) > MAX_SERVER_MESSAGE:
        return f": {message[:MAX_SERVER_MESSAGE].rstrip()}…"

    return f": {message.rstrip('.')}."


def _retry_after(response: httpx.Response) -> float | None:
    try:
        seconds = float(response.headers.get("retry-after", ""))
    except ValueError:  # missing, or an HTTP date; fall back to our own backoff
        return None

    return seconds if math.isfinite(seconds) and seconds >= 0 else None


def _without_rejected_option(body: dict[str, Any], error: dict[str, Any]) -> dict[str, Any] | None:
    """The request again, without the option the server says it does not take.

    "OpenAI-compatible" servers differ: reasoning models take `max_completion_tokens`
    and no `temperature`, not every model can stop reasoning, and older servers have no
    JSON schema mode. None of them is essential, because every reply is validated
    afterwards (ADR-014).
    """

    complaint = f"{error.get('param')} {error.get('message')}"

    if "response_format" in body and re.search("response_format|json_schema", complaint):
        option = "response_format"
    elif "reasoning_effort" in body and re.search("reasoning|think", complaint):
        option = "reasoning_effort"
    elif "max_tokens" in body and "max_tokens" in complaint:
        option = "max_tokens"
    elif "temperature" in body and "temperature" in complaint:
        option = "temperature"
    else:
        return None

    logger.debug("The AI server does not take '%s'; asking again without it.", option)
    adapted = {name: value for name, value in body.items() if name != option}

    if option == "max_tokens":
        adapted["max_completion_tokens"] = body["max_tokens"]

    return adapted


class OpenAICompatibleProvider(BaseProvider):
    """An AI server at the configured address, speaking OpenAI's chat completions API."""

    def __init__(self, settings: Settings, credential: Credential | None) -> None:
        if settings.base_url is None:
            raise ConfigError(
                "The openai-compatible provider needs your AI server's address. For Ollama: "
                "diffsage config set base_url http://localhost:11434/v1"
            )

        self._base_url = settings.base_url
        self._timeout = settings.timeout
        self._local = _is_this_computer(settings.base_url)
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {credential.api_key}"} if credential else None,
            # A redirect could carry the diff to another server; it is reported instead.
            follow_redirects=False,
            # HTTP_PROXY must not take a request meant for this computer off it.
            trust_env=not self._local,
        )

    def _send(
        self, method: str, path: str, timeout: int, body: dict[str, Any] | None = None
    ) -> httpx.Response:
        try:
            return self._client.request(
                method, f"{self._base_url}{path}", json=body, timeout=timeout
            )

        except httpx.ConnectTimeout as error:
            raise ProviderUnavailableError(
                f"The AI server at {self._base_url} could not be reached."
            ) from error

        except httpx.TimeoutException as error:
            # Not retried: the same model would need as long again.
            raise ProviderError(
                f"The AI server at {self._base_url} did not answer within {timeout} "
                "seconds. A local model can need longer, above all for its first reply; allow "
                "more: diffsage config set timeout <seconds>"
            ) from error

        except httpx.TransportError as error:
            if self._local and isinstance(error, httpx.ConnectError):
                # Not retried: a server that is not running will not start by itself.
                raise ProviderError(
                    f"Nothing is running at {self._base_url}. Start your AI server "
                    "(for Ollama: ollama serve) and try again."
                ) from error

            raise ProviderUnavailableError(
                f"The AI server at {self._base_url} could not be reached: {error}"
            ) from error

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        return self._send("POST", "/chat/completions", self._timeout, body)

    def server_status(self) -> ServerStatus:
        response = self._send("GET", "/models", min(self._timeout, STATUS_TIMEOUT_SECONDS))
        models = None

        if response.status_code == 200:
            listed = _json_object(response).get("data")

            if isinstance(listed, list):
                models = [
                    entry["id"]
                    for entry in listed
                    if isinstance(entry, dict) and isinstance(entry.get("id"), str)
                ]
        elif response.status_code in (401, 403, 429) or response.status_code >= 500:
            self._raise_error(response, _error_fields(response), model="")

        return ServerStatus(self._base_url, models, self._local)

    def _raise_error(self, response: httpx.Response, error: dict[str, Any], model: str) -> None:
        status = response.status_code
        message = _server_message(error)

        if status in (401, 403):
            raise AuthenticationError(
                f"The AI server at {self._base_url} refused the API key{message} "
                "Store the right one with 'diffsage auth set openai-compatible'."
            )

        if status == 404:
            # A server that has the API but not the model says so in a JSON error.
            if "model" in message.lower():
                raise ModelNotFoundError(
                    f"The AI server at {self._base_url} has no model '{model}'. Choose one it "
                    "has: diffsage config set model <name>"
                )

            raise InvalidRequestError(
                f"There is no OpenAI-compatible API at {self._base_url}. The address usually "
                "ends in /v1, such as http://localhost:11434/v1"
            )

        if status == 429:
            raise RateLimitError(
                f"The AI server's rate limit was exceeded{message}",
                retry_after=_retry_after(response),
            )

        if error.get("code") == "content_filter":
            raise ContentBlockedError(f"The AI server blocked the prompt{message}")

        if status == 408 or status >= 500:
            raise ProviderUnavailableError(f"The AI server failed (HTTP {status}){message}")

        if status < 400:
            raise ProviderError(
                f"The AI server at {self._base_url} did not answer as an API (HTTP {status}). "
                "Check the address: diffsage config get base_url"
            )

        raise InvalidRequestError(f"The AI server rejected the request{message}")

    def generate(self, request: ProviderRequest) -> ProviderResponse:
        start_time = time.perf_counter()

        body: dict[str, Any] = {
            "model": request.model,
            "messages": [{"role": "user", "content": request.prompt}],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            # Describing a diff needs no reasoning, and a local model that reasons first
            # took 2 minutes for a message it writes in seconds without.
            "reasoning_effort": "none",
        }

        if request.response_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "schema": request.response_schema},
            }

        response = self._post(body)

        # Each pass drops one option from the request, so this ends.
        while response.status_code != 200:
            error = _error_fields(response)
            adapted = (
                _without_rejected_option(body, error)
                if response.status_code in (400, 422)
                else None
            )

            if adapted is None:
                self._raise_error(response, error, request.model)
            else:
                body = adapted
                response = self._post(body)

        latency_ms = round((time.perf_counter() - start_time) * 1000)

        return self._to_response(_json_object(response), request, latency_ms)

    def _to_response(
        self, reply: dict[str, Any], request: ProviderRequest, latency_ms: int
    ) -> ProviderResponse:
        try:
            choice = reply["choices"][0]
            content = choice["message"].get("content")
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise ProviderError(
                f"The server at {self._base_url} did not reply in OpenAI's format. Check the "
                "address: diffsage config get base_url"
            ) from error

        finish_reason = choice.get("finish_reason")

        if finish_reason == "length":
            raise ResponseTruncatedError(
                f"The AI's reply was cut off at the output limit of {request.max_tokens} tokens."
            )

        if finish_reason == "content_filter":
            raise ContentBlockedError("The AI server stopped the reply (reason: content_filter).")

        text = _THINKING.sub("", content) if isinstance(content, str) else ""

        if not text.strip():
            raise EmptyResponseError("The AI server returned an empty reply.")

        usage = reply.get("usage")
        usage = usage if isinstance(usage, dict) else {}

        return ProviderResponse(
            content=text,
            provider="openai-compatible",
            model=reply.get("model") or request.model,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            finish_reason=finish_reason,
            latency_ms=latency_ms,
        )
