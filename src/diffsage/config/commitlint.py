"""commitlint rules as DiffSage commit rules.

Only rules that stop a commit (level 2) are taken; level 1 only warns in commitlint too.
DiffSage applies the five below. Every other one is listed by unsupported(): commitlint
still checks it wherever the team runs commitlint, but DiffSage does not.
"""

from typing import Any

# The DiffSage rules commitlint sets when a repository has a commitlint configuration.
# .diffsage.toml may add only the others (the ticket and breaking-change rules).
COMMITLINT_RULE_FOR = {
    "types": "type-enum",
    "scopes": "scope-enum",
    "scope_required": "scope-empty",
    "max_subject_length": "header-max-length",
    "body_required": "body-empty",
}
COMMITLINT_KEYS = tuple(COMMITLINT_RULE_FOR)

ERROR = 2


def _active(rule: Any) -> tuple[str, Any] | None:
    """(when, value) of a rule that stops a commit, or None."""

    if not isinstance(rule, list) or len(rule) < 2 or rule[0] != ERROR:
        return None

    return rule[1], rule[2] if len(rule) > 2 else None


def policy_values(rules: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The [commit] values commitlint's rules set, and the active rules DiffSage does not
    apply."""

    values: dict[str, Any] = {}
    unsupported: list[str] = []

    for name, rule in rules.items():
        active = _active(rule)

        if active is None:
            continue

        when, value = active

        if name == "type-enum" and when == "always" and isinstance(value, list):
            values["types"] = value
        elif name == "scope-enum" and when == "always":
            scopes = value.get("scopes") if isinstance(value, dict) else value
            if isinstance(scopes, list) and scopes:
                values["scopes"] = scopes
        elif name == "scope-empty" and when == "never":
            values["scope_required"] = True
        elif name == "header-max-length" and when == "always" and isinstance(value, int):
            values["max_subject_length"] = value
        elif name == "body-empty" and when == "never":
            values["body_required"] = True
        elif name not in _ALREADY_CHECKED:
            unsupported.append(name)

    return values, unsupported


# Always true of a message DiffSage accepts, whatever the rules say.
_ALREADY_CHECKED = {"type-empty", "subject-empty"}
