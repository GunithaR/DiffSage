import re
from dataclasses import dataclass

from diffsage.exceptions import CommitMessageCheckError, InvalidCommitMessageError
from diffsage.models.commit_message import CommitMessage
from diffsage.models.commit_policy import CONVENTIONAL_TYPES, DEFAULT_COMMIT_POLICY, CommitPolicy

__all__ = ["CONVENTIONAL_TYPES", "CheckResult", "CommitMessageParser", "check_commit_message"]

# <type>[(<scope>)][!]: <subject>
HEADER = re.compile(
    # Letters, then letters, digits or "-": a team's own types, such as "hot-fix".
    r"^(?P<type>[A-Za-z][A-Za-z0-9-]*)"
    r"(?:\((?P<scope>[^()\s][^()]*)\))?"
    r"(?P<breaking>!)?"
    r":\s*(?P<subject>\S.*)$"
)
FENCE = re.compile(r"^\s*```")


def _without_fences(lines: list[str]) -> list[str]:
    """Drop Markdown code fence lines (```, ```text, ...) that models often add."""

    return [line for line in lines if not FENCE.match(line)]


def _without_preamble(lines: list[str], types: tuple[str, ...]) -> list[str]:
    """Skip leading chatter such as "Here is your commit message:" when a valid
    Conventional Commit header follows it."""

    for index, line in enumerate(lines):
        match = HEADER.match(line.strip())

        if match and match.group("type").lower() in types:
            return lines[index:]

    return lines


def _trim_blank_lines(lines: list[str]) -> list[str]:
    start, end = 0, len(lines)

    while start < end and not lines[start].strip():
        start += 1

    while end > start and not lines[end - 1].strip():
        end -= 1

    return [line.rstrip() for line in lines[start:end]]


# Messages Git writes itself (merges, reverts, `git commit --fixup/--squash`): accepted as
# written, so a commit-msg hook never blocks them.
GIT_GENERATED = re.compile(r'^(Merge |Revert "|fixup! |squash! |amend! )')
# Conventional Commits needs ": " after the type, scope and "!".
STRICT_HEADER = re.compile(r"^[A-Za-z][A-Za-z0-9-]*(?:\([^()\s][^()]*\))?!?: \S")
# `git commit -v` adds this line; it and everything after it (the diff) are not committed.
SCISSORS = "# ------------------------ >8 ------------------------"


def _as_git_commits_it(text: str) -> list[str]:
    """The message lines Git will commit: comment lines and anything from the scissors
    line on are removed, as Git does after the commit-msg hook has run."""

    lines = text.splitlines()

    if SCISSORS in lines:
        lines = lines[: lines.index(SCISSORS)]

    return _trim_blank_lines([line for line in lines if not line.startswith("#")])


def has_message_text(text: str) -> bool:
    """True if Git would commit some text from this message file, not only comments."""

    return bool(_as_git_commits_it(text))


@dataclass(slots=True)
class CheckResult:
    message: CommitMessage | None
    # Set when the message was accepted without checking, such as a merge message.
    skipped: str | None = None


# A footer that says what breaks (Conventional Commits accepts both spellings).
BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: \S")


def _policy_problems(message: CommitMessage, lines: list[str], policy: CommitPolicy) -> list[str]:
    """Every rule of the repository's [commit] section that the message breaks."""

    problems: list[str] = []
    header = lines[0].strip()
    has_breaking_footer = any(BREAKING_FOOTER.match(line) for line in lines[1:])

    if policy.scopes and message.scope is not None and message.scope not in policy.scopes:
        problems.append(
            f"'{message.scope}' is not an allowed scope. Use one of: {', '.join(policy.scopes)}."
        )

    if policy.scope_required and message.scope is None:
        problems.append(f"A scope is required, as in '{message.type}(<scope>): {message.subject}'.")

    if policy.max_subject_length is not None and len(header) > policy.max_subject_length:
        problems.append(
            f"The first line is {len(header)} characters long; the limit is "
            f"{policy.max_subject_length}."
        )

    if policy.body_required and not message.body:
        problems.append(
            "A body is required: after the first line, leave a blank line and say what "
            "changed and why."
        )

    if not policy.allow_breaking and (message.breaking or has_breaking_footer):
        problems.append("Breaking changes are not allowed in this repository.")
    elif policy.breaking_needs_footer and message.breaking and not has_breaking_footer:
        problems.append(
            "A breaking change needs a line in the body saying what breaks: "
            "'BREAKING CHANGE: <what breaks>'."
        )

    if (
        policy.ticket_required
        and policy.ticket_pattern is not None
        and not re.search(policy.ticket_pattern, "\n".join(lines))
    ):
        problems.append(f"Mention the ticket, matching '{policy.ticket_pattern}'.")

    return problems


def _type_problem(commit_type: str, policy: CommitPolicy) -> str:
    if policy.types == CONVENTIONAL_TYPES:
        return f"'{commit_type}' is not a Conventional Commit type. Use one of: " + (
            ", ".join(CONVENTIONAL_TYPES) + "."
        )

    return f"'{commit_type}' is not an allowed commit type. Use one of: {', '.join(policy.types)}."


def check_commit_message(text: str, policy: CommitPolicy = DEFAULT_COMMIT_POLICY) -> CheckResult:
    """Check a message written by a person (or a hook) against Conventional Commits and
    the repository's rules.

    Unlike CommitMessageParser.parse, which cleans up AI replies, nothing is skipped or
    repaired: the first line must be the header, and the body must follow a blank line.
    Every broken rule of `policy` is reported at once, so one edit can fix them all.
    """

    lines = _as_git_commits_it(text)

    if not lines:
        raise CommitMessageCheckError("The commit message is empty.")

    header = lines[0].strip()

    if GIT_GENERATED.match(header):
        return CheckResult(None, skipped="it was written by Git (merge, revert, fixup or squash)")

    match = HEADER.match(header)

    if match is None or not STRICT_HEADER.match(header):
        raise CommitMessageCheckError(
            "The first line must look like '<type>[(scope)][!]: <subject>', for example "
            f"'feat(cli): add version flag'. Got: '{header}'"
        )

    commit_type = match.group("type").lower()

    if commit_type not in policy.types:
        raise CommitMessageCheckError(_type_problem(commit_type, policy))

    if len(lines) > 1 and lines[1].strip():
        raise CommitMessageCheckError("Leave a blank line between the first line and the body.")

    message = CommitMessage(
        type=commit_type,
        scope=match.group("scope").strip() if match.group("scope") else None,
        subject=match.group("subject").strip(),
        body=_trim_blank_lines(lines[1:]),
        breaking=match.group("breaking") is not None,
    )

    problems = _policy_problems(message, lines, policy)

    if problems:
        rules = f" (rules from {policy.source})" if policy.source else ""
        raise CommitMessageCheckError(" ".join(problems) + rules)

    return CheckResult(message)


class CommitMessageParser:
    @staticmethod
    def parse(message: str, policy: CommitPolicy = DEFAULT_COMMIT_POLICY) -> CommitMessage:
        """Tidy an AI reply into a commit message whose type is one of `policy`'s types.

        Only the format and the type are required here; the rest of the rules are
        checked by check_commit_message, as for a message written by a person.
        """

        lines = _trim_blank_lines(
            _without_preamble(_without_fences(message.splitlines()), policy.types)
        )

        if not lines:
            raise InvalidCommitMessageError("Commit message is empty.")

        header = lines[0].strip()
        match = HEADER.match(header)

        if match is None:
            raise InvalidCommitMessageError(
                "The first line must look like '<type>[(scope)][!]: <subject>', for example "
                f"'feat(cli): add version flag'. Got: '{header}'"
            )

        commit_type = match.group("type").lower()

        if commit_type not in policy.types:
            raise InvalidCommitMessageError(_type_problem(commit_type, policy))

        return CommitMessage(
            type=commit_type,
            scope=match.group("scope").strip() if match.group("scope") else None,
            subject=match.group("subject").strip(),
            body=_trim_blank_lines(lines[1:]),
            breaking=match.group("breaking") is not None,
        )
