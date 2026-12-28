import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from diffsage.config.paths import display_path
from diffsage.config.schema import (
    CONFIG_KEYS,
    PERSONAL_KEY_REASON,
    PERSONAL_KEYS,
    PartialCommitConfig,
    PartialDiffSageConfig,
    PartialHooksConfig,
)
from diffsage.exceptions import ConfigError


def _describe_validation_error(error: ValidationError) -> str:
    """Summarise pydantic errors as 'section.key: problem (got value)'."""

    problems = []

    for detail in error.errors():
        location = ".".join(str(part) for part in detail["loc"])
        problem = f"{location}: {detail['msg']}"

        if "input" in detail and not isinstance(detail["input"], dict):
            problem += f" (got {detail['input']!r})"

        problems.append(problem)

    return "; ".join(problems)


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as file:
            return tomllib.load(file)

    except FileNotFoundError as error:
        raise ConfigError(f"Configuration file not found: {display_path(path)}") from error

    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"Invalid TOML syntax in {display_path(path)}: {error}") from error

    except OSError as error:
        raise ConfigError(
            f"Cannot read configuration file {display_path(path)}: {error.strerror}"
        ) from error


def load_config(path: Path) -> PartialDiffSageConfig:
    """Load a configuration file."""

    data = _read_toml(path)

    try:
        return PartialDiffSageConfig.model_validate(data)

    except ValidationError as error:
        raise ConfigError(
            f"Invalid configuration in {display_path(path)}: {_describe_validation_error(error)}"
        ) from error


def load_repository_config(path: Path) -> PartialDiffSageConfig:
    """Load a repository's .diffsage.toml, refusing the settings only a person may choose.

    Refused rather than ignored: a team that put one there must learn it has no effect.
    """

    config = load_config(path)

    for key in sorted(PERSONAL_KEYS):
        section, option = CONFIG_KEYS[key]

        if getattr(getattr(config, section), option, None) is not None:
            raise ConfigError(
                f"{display_path(path)} sets {section}.{option}: "
                + PERSONAL_KEY_REASON.format(key=key)
            )

    return config


def _load_section[M: BaseModel](path: Path, name: str, model: type[M]) -> M:
    """Load only the [name] section of a configuration file.

    The commit check and the hooks read nothing else, so a mistake in another section
    (an unknown model, say) never stops them.
    """

    section = _read_toml(path).get(name, {})

    if not isinstance(section, dict):
        raise ConfigError(
            f"Invalid configuration in {display_path(path)}: {name}: must be a [{name}] section"
        )

    try:
        return model.model_validate(section)

    except ValidationError as error:
        problems = _describe_validation_error(error)
        raise ConfigError(
            f"Invalid configuration in {display_path(path)}: "
            + "; ".join(f"{name}.{problem}" for problem in problems.split("; "))
        ) from error


def load_commit_section(path: Path) -> PartialCommitConfig:
    return _load_section(path, "commit", PartialCommitConfig)


def load_hooks_section(path: Path) -> PartialHooksConfig:
    return _load_section(path, "hooks", PartialHooksConfig)
