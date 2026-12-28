import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from diffsage.config.defaults import DEFAULT_CONFIG, PROVIDER_DEFAULTS
from diffsage.config.file_loader import load_config, load_repository_config
from diffsage.config.paths import display_path, get_global_config_path, get_local_config_path
from diffsage.config.schema import CONFIG_KEYS, DiffSageConfig, PartialDiffSageConfig
from diffsage.config.scope import ConfigScope
from diffsage.config.settings import Settings
from diffsage.exceptions import ConfigError, LocalConfigUnavailableError, UsageError
from diffsage.models.config import ConfigSources

# Environment variable -> (config section, option)
ENVIRONMENT_VARIABLES: dict[str, tuple[str, str]] = {
    "DIFFSAGE_PROVIDER": ("ai", "provider"),
    "DIFFSAGE_AI_MODEL": ("ai", "model"),
    "DIFFSAGE_BASE_URL": ("ai", "base_url"),
    "DIFFSAGE_CREDENTIAL_PROFILE": ("ai", "credential_profile"),
    "DIFFSAGE_MAX_OUTPUT_TOKENS": ("ai", "max_output_tokens"),
    "DIFFSAGE_MAX_DIFF_CHARACTERS": ("ai", "max_diff_characters"),
    "DIFFSAGE_TIMEOUT": ("network", "timeout"),
    "DIFFSAGE_MAX_RETRIES": ("network", "max_retries"),
    "DIFFSAGE_LOG_LEVEL": ("logging", "level"),
}


# Command-line flag -> (config section, option). Values given for one run only.
COMMAND_LINE_OPTIONS: dict[str, tuple[str, str]] = {
    "--provider": ("ai", "provider"),
    "--model": ("ai", "model"),
    "--base-url": ("ai", "base_url"),
    "--profile": ("ai", "credential_profile"),
    "--timeout": ("network", "timeout"),
    "--max-retries": ("network", "max_retries"),
}


def _command_line_overrides(command_line: dict[str, Any]) -> PartialDiffSageConfig:
    """Validate flag values against the same schema as config files and variables.

    A bad flag value means the command was called wrongly, so it is a usage error.
    """

    data: dict[str, dict[str, Any]] = {}

    for flag, value in command_line.items():
        section, option = COMMAND_LINE_OPTIONS[flag]
        data.setdefault(section, {})[option] = value

    try:
        return PartialDiffSageConfig.model_validate(data)

    except ValidationError as error:
        flag_for = {location: flag for flag, location in COMMAND_LINE_OPTIONS.items()}
        problems = []

        for detail in error.errors():
            location = tuple(str(part) for part in detail["loc"])
            flag = flag_for.get((location[0], location[-1]), ".".join(location))
            problems.append(f"{flag}: {detail['msg']} (got {detail['input']!r})")

        raise UsageError(f"Invalid value for {'; '.join(problems)}") from error


def _environment_overrides() -> PartialDiffSageConfig:
    """Validate DIFFSAGE_* variables against the same schema as the config files."""

    data: dict[str, dict[str, str]] = {}

    for name, (section, option) in ENVIRONMENT_VARIABLES.items():
        value = os.environ.get(name)

        if value is not None:
            data.setdefault(section, {})[option] = value

    try:
        return PartialDiffSageConfig.model_validate(data)

    except ValidationError as error:
        variable_for = {location: name for name, location in ENVIRONMENT_VARIABLES.items()}
        problems = []

        for detail in error.errors():
            location = tuple(str(part) for part in detail["loc"])
            name = variable_for.get((location[0], location[-1]), ".".join(location))
            problems.append(f"{name}: {detail['msg']} (got {detail['input']!r})")

        raise ConfigError(f"Invalid environment variable {'; '.join(problems)}") from error


def _merge_dict(
    base: Mapping[str, Any],
    override: Mapping[str, Any],
) -> dict[str, Any]:
    """Recursively merge two mappings into a new dictionary."""

    merged = dict(base)

    for key, value in override.items():
        if key in merged and isinstance(merged[key], Mapping) and isinstance(value, Mapping):
            merged[key] = _merge_dict(merged[key], value)
        else:
            merged[key] = value

    return merged


def _merge_config(
    base: DiffSageConfig,
    override: PartialDiffSageConfig,
) -> DiffSageConfig:
    """Merge two configuration models."""

    merged = _merge_dict(
        base.model_dump(),
        override.model_dump(exclude_unset=True),
    )

    return DiffSageConfig.model_validate(merged)


def _merge_layers(base: DiffSageConfig, layers: list[PartialDiffSageConfig]) -> DiffSageConfig:
    for layer in layers:
        base = _merge_config(base, layer)

    return base


def _to_settings(config: DiffSageConfig) -> Settings:
    """Convert a configuration model into runtime settings."""

    return Settings(
        provider=config.ai.provider,
        ai_model=config.ai.model,
        credential_profile=config.ai.credential_profile,
        max_output_tokens=config.ai.max_output_tokens,
        max_diff_characters=config.ai.max_diff_characters,
        timeout=config.network.timeout,
        max_retries=config.network.max_retries,
        log_level=config.logging.level,
        base_url=config.ai.base_url,
    )


def default_settings() -> Settings:
    """Return the built-in default settings, ignoring config files and environment."""

    return _to_settings(DEFAULT_CONFIG)


def resolve_settings(command_line: dict[str, Any] | None = None) -> Settings:
    """Resolve application settings from all configuration sources.

    Sources, later overriding earlier: built-in defaults, the global config file, the
    repository's .diffsage.toml, DIFFSAGE_* environment variables, then command-line
    flags (`command_line`: flag -> value, for this run only). `.env` files are
    deliberately not read: loading one copies every variable in it, including unrelated
    secrets, into DiffSage's environment and every git/gh subprocess it starts.
    """

    layers: list[PartialDiffSageConfig] = []
    global_config_path = get_global_config_path()

    if global_config_path.exists():
        layers.append(load_config(global_config_path))

    local_config_path = get_local_config_path()

    if local_config_path is not None and local_config_path.exists():
        layers.append(load_repository_config(local_config_path))

    layers.append(_environment_overrides())

    if command_line:
        layers.append(_command_line_overrides(command_line))

    config = _merge_layers(DEFAULT_CONFIG, layers)
    provider_defaults = PROVIDER_DEFAULTS.get(config.ai.provider)

    if provider_defaults is not None:
        # Any layer can name the provider, so its defaults are known only now; they still
        # go below every layer.
        config = _merge_layers(DEFAULT_CONFIG, [provider_defaults, *layers])

    return _to_settings(config)


def resolve_config_path(scope: ConfigScope) -> Path:
    """Return the configuration file path for the given scope."""

    if scope is ConfigScope.GLOBAL:
        return get_global_config_path()

    local_path = get_local_config_path()

    if local_path is None:
        raise LocalConfigUnavailableError()

    return local_path


def configuration_sources(command_line: dict[str, Any] | None = None) -> ConfigSources:
    """Return the configuration files, environment variables and flags that apply."""

    global_path = get_global_config_path()
    local_path = get_local_config_path()

    return ConfigSources(
        global_file=global_path if global_path.exists() else None,
        local_file=local_path if local_path is not None and local_path.exists() else None,
        environment=[name for name in ENVIRONMENT_VARIABLES if name in os.environ],
        command_line=[flag for flag in COMMAND_LINE_OPTIONS if flag in (command_line or {})],
    )


def setting_origins(command_line: dict[str, Any] | None = None) -> dict[str, str]:
    """For each setting (CONFIG_KEYS name), the last place that set it, in the order
    resolve_settings() applies them: "default", a config file, a variable or a flag."""

    def keys(partial: PartialDiffSageConfig) -> set[tuple[str, str]]:
        dumped = partial.model_dump(exclude_unset=True, exclude={"commit"})
        return {(section, option) for section, values in dumped.items() for option in values}

    layers: list[tuple[str, set[tuple[str, str]]]] = []
    global_path = get_global_config_path()

    if global_path.exists():
        layers.append((display_path(global_path), keys(load_config(global_path))))

    local_path = get_local_config_path()

    if local_path is not None and local_path.exists():
        layers.append((local_path.name, keys(load_repository_config(local_path))))

    for name, location in ENVIRONMENT_VARIABLES.items():
        if name in os.environ:
            layers.append((name, {location}))

    for flag, location in COMMAND_LINE_OPTIONS.items():
        if flag in (command_line or {}):
            layers.append((flag, {location}))

    origins: dict[str, str] = {}

    for key, location in CONFIG_KEYS.items():
        origins[key] = "default"

        for source, locations in layers:
            if location in locations:
                origins[key] = source

    return origins
