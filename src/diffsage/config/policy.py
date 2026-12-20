"""The repository's commit message rules: the [commit] section of the config files.

A repository with rules of its own (a commitlint configuration, or a [commit] section in
its .diffsage.toml) uses exactly those, on every machine: the person's global [commit]
rules apply only in repositories without any. With commitlint, .diffsage.toml may add
only what commitlint lacks (the ticket and breaking-change rules), so a team keeps one
rule set. DIFFSAGE_* variables and command-line flags are never read here, so no one can
loosen a team's rules for one run.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from diffsage.commitlint.client import CommitlintClient, find_config
from diffsage.config.commitlint import COMMITLINT_KEYS, COMMITLINT_RULE_FOR, policy_values
from diffsage.config.file_loader import load_commit_section
from diffsage.config.paths import (
    display_path,
    find_repository_root,
    get_global_config_path,
    get_local_config_path,
)
from diffsage.config.schema import PartialCommitConfig
from diffsage.exceptions import ConfigError
from diffsage.logging.logger import get_logger
from diffsage.models.commit_policy import DEFAULT_COMMIT_POLICY, CommitPolicy

logger = get_logger(__name__)


def _or[T](value: T | None, default: T) -> T:
    return default if value is None else value


def _commitlint_values(root: Path, config: Path) -> tuple[dict[str, Any], list[str]]:
    values, unsupported = policy_values(CommitlintClient(root).rules(config))

    if unsupported:
        logger.info(
            "commitlint rules DiffSage does not apply (commitlint still does): %s",
            ", ".join(sorted(unsupported)),
        )

    try:
        checked = PartialCommitConfig.model_validate(values).model_dump(exclude_none=True)
    except ValidationError as error:
        problems = "; ".join(
            f"{COMMITLINT_RULE_FOR.get(str(detail['loc'][0]), detail['loc'][0])}: {detail['msg']}"
            for detail in error.errors()
        )
        raise ConfigError(
            f"Cannot use the commitlint rules in {config.name}: {problems}"
        ) from error

    return checked, sorted(unsupported)


@dataclass(frozen=True, slots=True)
class CommitPolicyResolution:
    """The rules, and for `diffsage config show` where each one came from."""

    policy: CommitPolicy
    # Rule -> where it was set; a rule left out has its built-in default.
    origins: dict[str, str]
    # Active commitlint rules DiffSage does not apply (commitlint still does).
    unsupported: list[str]


def load_commit_policy() -> CommitPolicy:
    return resolve_commit_policy().policy


def resolve_commit_policy() -> CommitPolicyResolution:
    rules: dict[str, Any] = {}
    origins: dict[str, str] = {}
    sources: list[str] = []
    unsupported: list[str] = []

    def take(values: dict[str, Any], source: str) -> None:
        rules.update(values)
        origins.update(dict.fromkeys(values, source))
        sources.append(source)

    root = find_repository_root()
    commitlint_config = find_config(root) if root is not None else None
    local_path = get_local_config_path()
    local_values: dict[str, Any] = {}

    if local_path is not None and local_path.exists():
        local_values = load_commit_section(local_path).model_dump(exclude_none=True)

    if commitlint_config is None and not local_values:
        # No rules of the repository's own: the person's rules, if any, apply.
        global_path = get_global_config_path()

        if global_path.exists():
            values = load_commit_section(global_path).model_dump(exclude_none=True)

            if values:
                take(values, display_path(global_path))
    else:
        # The repository has rules: exactly those, on every machine. A personal rule
        # filling in one the team left out would make two machines disagree.
        logger.debug("This repository has its own commit rules; personal ones are not used.")

    if root is not None and commitlint_config is not None:
        values, unsupported = _commitlint_values(root, commitlint_config)
        take(values, commitlint_config.name)

        for key in values:
            origins[key] = f"{commitlint_config.name} ({COMMITLINT_RULE_FOR[key]})"

    if local_path is not None and local_values:
        if commitlint_config is not None:
            repeated = [key for key in COMMITLINT_KEYS if key in local_values]

            if repeated:
                raise ConfigError(
                    f"{commitlint_config.name} already sets the commit rules, so "
                    f"{local_path.name} must not: remove commit.{', commit.'.join(repeated)} "
                    f"from it. With commitlint, {local_path.name} holds only the rules "
                    "commitlint lacks: the ticket and breaking-change rules."
                )

        # The repository's file is always at its root: its name says enough.
        take(local_values, local_path.name)

    merged = PartialCommitConfig.model_validate(rules)
    default = DEFAULT_COMMIT_POLICY

    policy = CommitPolicy(
        types=tuple(merged.types) if merged.types is not None else default.types,
        scopes=tuple(merged.scopes) if merged.scopes is not None else default.scopes,
        scope_required=_or(merged.scope_required, default.scope_required),
        max_subject_length=_or(merged.max_subject_length, default.max_subject_length),
        body_required=_or(merged.body_required, default.body_required),
        allow_breaking=_or(merged.allow_breaking, default.allow_breaking),
        breaking_needs_footer=_or(merged.breaking_needs_footer, default.breaking_needs_footer),
        ticket_pattern=_or(merged.ticket_pattern, default.ticket_pattern),
        ticket_required=_or(merged.ticket_required, default.ticket_required),
        source=" and ".join(dict.fromkeys(sources)) or None,
    )

    if policy.ticket_required and policy.ticket_pattern is None:
        raise ConfigError(
            f"Invalid configuration in {policy.source}: commit.ticket_required is true, but "
            'there is no commit.ticket_pattern to look for. Add one, such as "SHOP-[0-9]+".'
        )

    return CommitPolicyResolution(policy, origins, unsupported)
