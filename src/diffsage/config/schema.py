"""Configuration schema: the single source of truth for valid DiffSage settings.

Config files, DIFFSAGE_* environment variables and `diffsage config set` are all
validated against these models, so the same value is accepted or rejected everywhere.
"""

import re
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
)
from pydantic_core import PydanticCustomError

from diffsage.providers.factory import PROVIDERS

MIN_TIMEOUT_SECONDS = 1
MAX_TIMEOUT_SECONDS = 600
MIN_RETRIES = 0
MAX_RETRIES = 10
# Upper bound of the output limit current Gemini models accept.
MIN_OUTPUT_TOKENS = 1
MAX_OUTPUT_TOKENS = 65_536
# Diff size sent to the AI, in characters (about four per token).
MIN_DIFF_CHARACTERS = 1_000
MAX_DIFF_CHARACTERS = 1_000_000

# CLI key -> (config file section, option)
CONFIG_KEYS: dict[str, tuple[str, str]] = {
    "provider": ("ai", "provider"),
    "model": ("ai", "model"),
    "credential_profile": ("ai", "credential_profile"),
    "max_output_tokens": ("ai", "max_output_tokens"),
    "max_diff_characters": ("ai", "max_diff_characters"),
    "timeout": ("network", "timeout"),
    "max_retries": ("network", "max_retries"),
    "log_level": ("logging", "level"),
}


def _lower(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


def _upper(value: Any) -> Any:
    return value.strip().upper() if isinstance(value, str) else value


def _supported_provider(value: str) -> str:
    """Accept only providers in the provider registry, so adding a provider needs no
    change here. The message matches pydantic's own for a fixed list of values."""

    if value not in PROVIDERS:
        expected = " or ".join(repr(name) for name in PROVIDERS)
        raise PydanticCustomError(
            "literal_error", "Input should be {expected}", {"expected": expected}
        )

    return value


Provider = Annotated[str, BeforeValidator(_lower), AfterValidator(_supported_provider)]
Model = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Profile names are stored lowercased by `diffsage auth set --name`.
CredentialProfile = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1)
]
Timeout = Annotated[int, Field(ge=MIN_TIMEOUT_SECONDS, le=MAX_TIMEOUT_SECONDS)]
MaxRetries = Annotated[int, Field(ge=MIN_RETRIES, le=MAX_RETRIES)]
MaxOutputTokens = Annotated[int, Field(ge=MIN_OUTPUT_TOKENS, le=MAX_OUTPUT_TOKENS)]
MaxDiffCharacters = Annotated[int, Field(ge=MIN_DIFF_CHARACTERS, le=MAX_DIFF_CHARACTERS)]
LogLevel = Annotated[
    Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], BeforeValidator(_upper)
]


# A commit type as Git users write it: "feat", "fix", "hotfix", "release-notes".
_COMMIT_TYPE = re.compile(r"^[a-z][a-z0-9-]*$")
MIN_SUBJECT_LENGTH = 20
MAX_SUBJECT_LENGTH = 500


def _commit_types(values: list[str]) -> list[str]:
    types = [value.strip().lower() for value in values]

    if not types:
        raise PydanticCustomError("commit_types", "List at least one commit type")

    for commit_type in types:
        if not _COMMIT_TYPE.match(commit_type):
            raise PydanticCustomError(
                "commit_type",
                "'{value}' is not a commit type: use lowercase letters, digits and -",
                {"value": commit_type},
            )

    return list(dict.fromkeys(types))


def _scopes(values: list[str]) -> list[str]:
    scopes = [value.strip() for value in values]

    for scope in scopes:
        if not scope or "(" in scope or ")" in scope:
            raise PydanticCustomError(
                "scope", "'{value}' is not a scope: no empty names or brackets", {"value": scope}
            )

    return list(dict.fromkeys(scopes))


def _regular_expression(value: str) -> str:
    try:
        re.compile(value)
    except re.error as error:
        raise PydanticCustomError(
            "ticket_pattern",
            "'{value}' is not a valid regular expression: {problem}",
            {"value": value, "problem": str(error)},
        ) from error

    return value


CommitTypes = Annotated[list[str], AfterValidator(_commit_types)]
Scopes = Annotated[list[str], AfterValidator(_scopes)]
SubjectLength = Annotated[int, Field(ge=MIN_SUBJECT_LENGTH, le=MAX_SUBJECT_LENGTH)]
TicketPattern = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_regular_expression)
]


class _Section(BaseModel):
    # A misspelled key or section is an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")


class AIConfig(_Section):
    provider: Provider
    model: Model
    credential_profile: CredentialProfile
    max_output_tokens: MaxOutputTokens
    max_diff_characters: MaxDiffCharacters


class NetworkConfig(_Section):
    timeout: Timeout
    max_retries: MaxRetries


class LoggingConfig(_Section):
    level: LogLevel


class PartialCommitConfig(_Section):
    """[commit]: the repository's commit message rules. Read on its own by
    config/policy.py, never from DIFFSAGE_* variables or flags."""

    types: CommitTypes | None = None
    scopes: Scopes | None = None
    scope_required: StrictBool | None = None
    max_subject_length: SubjectLength | None = None
    body_required: StrictBool | None = None
    allow_breaking: StrictBool | None = None
    breaking_needs_footer: StrictBool | None = None
    ticket_pattern: TicketPattern | None = None
    ticket_required: StrictBool | None = None


class PartialHooksConfig(_Section):
    """[hooks]: what the Git hooks do. Read on its own by config/draft.py."""

    # false: the prepare-commit-msg hook drafts no message; the check still runs.
    draft: StrictBool | None = None


class DiffSageConfig(_Section):
    ai: AIConfig
    network: NetworkConfig
    logging: LoggingConfig
    # Accepted here so a file with [commit] loads; resolved by config/policy.py.
    commit: PartialCommitConfig = PartialCommitConfig()
    hooks: PartialHooksConfig = PartialHooksConfig()


class PartialAIConfig(_Section):
    provider: Provider | None = None
    model: Model | None = None
    credential_profile: CredentialProfile | None = None
    max_output_tokens: MaxOutputTokens | None = None
    max_diff_characters: MaxDiffCharacters | None = None


class PartialNetworkConfig(_Section):
    timeout: Timeout | None = None
    max_retries: MaxRetries | None = None


class PartialLoggingConfig(_Section):
    level: LogLevel | None = None


class PartialDiffSageConfig(_Section):
    ai: PartialAIConfig | None = None
    network: PartialNetworkConfig | None = None
    logging: PartialLoggingConfig | None = None
    commit: PartialCommitConfig | None = None
    hooks: PartialHooksConfig | None = None
