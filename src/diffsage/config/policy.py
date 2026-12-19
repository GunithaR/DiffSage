"""The repository's commit message rules: the [commit] section of the config files.

Read in this order, each file setting only what it lists: the built-in defaults, the
global config file, then the repository's .diffsage.toml. DIFFSAGE_* variables and
command-line flags are never read here, so no one can loosen a team's rules for one run.
"""

from typing import Any

from diffsage.config.file_loader import load_commit_section
from diffsage.config.paths import display_path, get_global_config_path, get_local_config_path
from diffsage.config.schema import PartialCommitConfig
from diffsage.exceptions import ConfigError
from diffsage.models.commit_policy import DEFAULT_COMMIT_POLICY, CommitPolicy


def _or[T](value: T | None, default: T) -> T:
    return default if value is None else value


def load_commit_policy() -> CommitPolicy:
    rules: dict[str, Any] = {}
    sources: list[str] = []

    local_path = get_local_config_path()

    for path in (get_global_config_path(), local_path):
        if path is None or not path.exists():
            continue

        values = load_commit_section(path).model_dump(exclude_none=True)

        if values:
            rules.update(values)
            # The repository's file is always at its root: its name says enough.
            sources.append(path.name if path == local_path else display_path(path))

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
