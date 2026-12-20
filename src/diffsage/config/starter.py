"""The commented .diffsage.toml that `diffsage init` writes.

Every rule is commented out, so the file changes nothing until the team uncomments the
rules it wants. A test keeps STARTER_RULES equal to the [commit] schema.
"""

from diffsage.config.commitlint import COMMITLINT_KEYS

# (key, example value as TOML, what it does), in the order the README lists them.
STARTER_RULES: tuple[tuple[str, str, str], ...] = (
    ("types", '["feat", "fix", "docs", "refactor", "test", "chore"]', "Allowed types."),
    ("scopes", '["api", "cli", "docs"]', "Allowed scopes. Leave out for any scope."),
    ("scope_required", "true", "Every message needs a scope."),
    ("max_subject_length", "72", "Characters in the first line. Leave out for no limit."),
    ("body_required", "true", "A body after the first line, saying what and why."),
    ("allow_breaking", "false", "Forbid breaking changes (feat!: ...)."),
    (
        "breaking_needs_footer",
        "true",
        'A breaking change needs a "BREAKING CHANGE: <what breaks>" line.',
    ),
    ("ticket_pattern", '"PROJ-[0-9]+"', "A regular expression for your ticket IDs."),
    (
        "ticket_required",
        "true",
        "Every message mentions a ticket; the draft takes it from the branch name.",
    ),
)

_HEADER = """\
# DiffSage settings for this repository. Commit this file, so everyone gets the same
# rules. See https://github.com/GunithaR/DiffSage#commit-rules
#
# Every line below is commented out: remove the "# " in front of a rule to use it.
# Check what is in effect with: diffsage config show
"""

_COMMITLINT_NOTE = """\
#
# This repository's commit rules come from {config}. Only the rules commitlint
# has no rule for go here; the others stay in {config}.
"""


def starter_config(commitlint_config: str | None = None) -> str:
    """The starter file; `commitlint_config` names the repository's commitlint file."""

    rules = STARTER_RULES

    if commitlint_config is not None:
        rules = tuple(rule for rule in rules if rule[0] not in COMMITLINT_KEYS)

    lines = [_HEADER.rstrip("\n")]

    if commitlint_config is not None:
        lines.append(_COMMITLINT_NOTE.format(config=commitlint_config).rstrip("\n"))

    lines += ["", "[commit]"]

    for key, example, meaning in rules:
        lines += [f"# {meaning}", f"# {key} = {example}", ""]

    return "\n".join(lines).rstrip("\n") + "\n"
