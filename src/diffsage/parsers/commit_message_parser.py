import re
from dataclasses import dataclass

from diffsage.exceptions import CommitMessageCheckError, InvalidCommitMessageError
from diffsage.models.commit_message import CommitMessage

CONVENTIONAL_TYPES = (
    "build",
    "chore",
    "ci",
    "docs",
    "feat",
    "fix",
    "perf",
    "refactor",
    "revert",
    "style",
    "test",
)

# <type>[(<scope>)][!]: <subject>
HEADER = re.compile(
    r"^(?P<type>[A-Za-z]+)"
    r"(?:\((?P<scope>[^()\s][^()]*)\))?"
    r"(?P<breaking>!)?"
    r":\s*(?P<subject>\S.*)$"
)
FENCE = re.compile(r"^\s*```")


def _without_fences(lines: list[str]) -> list[str]:
    """Drop Markdown code fence lines (```, ```text, ...) that models often add."""

    return [line for line in lines if not FENCE.match(line)]


def _without_preamble(lines: list[str]) -> list[str]:
    """Skip leading chatter such as "Here is your commit message:" when a valid
    Conventional Commit header follows it."""

    for index, line in enumerate(lines):
        match = HEADER.match(line.strip())

        if match and match.group("type").lower() in CONVENTIONAL_TYPES:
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
STRICT_HEADER = re.compile(r"^[A-Za-z]+(?:\([^()\s][^()]*\))?!?: \S")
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


def check_commit_message(text: str) -> CheckResult:
    """Check a message written by a person (or a hook) against Conventional Commits.

    Unlike CommitMessageParser.parse, which cleans up AI replies, nothing is skipped or
    repaired: the first line must be the header, and the body must follow a blank line.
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

    if commit_type not in CONVENTIONAL_TYPES:
        raise CommitMessageCheckError(
            f"'{commit_type}' is not a Conventional Commit type. Use one of: "
            + ", ".join(CONVENTIONAL_TYPES)
            + "."
        )

    if len(lines) > 1 and lines[1].strip():
        raise CommitMessageCheckError("Leave a blank line between the first line and the body.")

    return CheckResult(
        CommitMessage(
            type=commit_type,
            scope=match.group("scope").strip() if match.group("scope") else None,
            subject=match.group("subject").strip(),
            body=_trim_blank_lines(lines[1:]),
            breaking=match.group("breaking") is not None,
        )
    )


class CommitMessageParser:
    @staticmethod
    def parse(message: str) -> CommitMessage:
        lines = _trim_blank_lines(_without_preamble(_without_fences(message.splitlines())))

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

        if commit_type not in CONVENTIONAL_TYPES:
            raise InvalidCommitMessageError(
                f"'{commit_type}' is not a Conventional Commit type. Use one of: "
                + ", ".join(CONVENTIONAL_TYPES)
                + "."
            )

        return CommitMessage(
            type=commit_type,
            scope=match.group("scope").strip() if match.group("scope") else None,
            subject=match.group("subject").strip(),
            body=_trim_blank_lines(lines[1:]),
            breaking=match.group("breaking") is not None,
        )
