"""The repository's commit message rules: the [commit] section of the config files.

Read in this order, each file setting only what it lists: the built-in defaults, the
global config file, the repository's commitlint configuration if it has one, then the
repository's .diffsage.toml. With commitlint, .diffsage.toml may add only what commitlint
lacks (the ticket and breaking-change rules), so a team keeps one rule set. DIFFSAGE_* variables and
command-line flags are never read here, so no one can loosen a team's rules for one run.
"""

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


def _commitlint_values(root: Path, config: Path) -> dict[str, Any]:
    values, unsupported = policy_values(CommitlintClient(root).rules(config))

    if unsupported:
        logger.info(
            "commitlint rules DiffSage does not apply (commitlint still does): %s",
            ", ".join(sorted(unsupported)),
        )

    try:
        return PartialCommitConfig.model_validate(values).model_dump(exclude_none=True)
    except ValidationError as error:
        problems = "; ".join(
            f"{COMMITLINT_RULE_FOR.get(str(detail['loc'][0]), detail['loc'][0])}: {detail['msg']}"
            for detail in error.errors()
        )
        raise ConfigError(
            f"Cannot use the commitlint rules in {config.name}: {problems}"
        ) from error


def load_commit_policy() -> CommitPolicy:
    rules: dict[str, Any] = {}
    sources: list[str] = []

    global_path = get_global_config_path()

    if global_path.exists():
        values = load_commit_section(global_path).model_dump(exclude_none=True)

        if values:
            rules.update(values)
            sources.append(display_path(global_path))

    root = find_repository_root()
    commitlint_config = find_config(root) if root is not None else None

    if root is not None and commitlint_config is not None:
        # The repository's commitlint wins over personal rules for what it covers.
        for key in COMMITLINT_KEYS:
            rules.pop(key, None)

        rules.update(_commitlint_values(root, commitlint_config))
        sources.append(commitlint_config.name)

    local_path = get_local_config_path()

    if local_path is not None and local_path.exists():
        values = load_commit_section(local_path).model_dump(exclude_none=True)

        if commitlint_config is not None:
            repeated = [key for key in COMMITLINT_KEYS if key in values]

            if repeated:
                raise ConfigError(
                    f"{commitlint_config.name} already sets the commit rules, so "
                    f"{local_path.name} must not: remove commit.{', commit.'.join(repeated)} "
                    f"from it. With commitlint, {local_path.name} holds only the rules "
                    "commitlint lacks: the ticket and breaking-change rules."
                )

        if values:
            rules.update(values)
            # The repository's file is always at its root: its name says enough.
            sources.append(local_path.name)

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
        source=" and ".join(sources) or None,
    )

    if policy.ticket_required and policy.ticket_pattern is None:
        raise ConfigError(
            f"Invalid configuration in {policy.source}: commit.ticket_required is true, but "
            'there is no commit.ticket_pattern to look for. Add one, such as "SHOP-[0-9]+".'
        )

    return policy
