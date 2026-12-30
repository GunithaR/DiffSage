"""Release notes from the commits between two tags.

The grouping uses no AI: the same commits always give the same sections.
"""

import re

from diffsage.exceptions import GitError
from diffsage.git.client import GitClient
from diffsage.logging.logger import get_logger
from diffsage.models.commit_policy import CommitPolicy
from diffsage.models.release_notes import ReleaseChange, ReleaseChanges, ReleaseSection
from diffsage.parsers.commit_message_parser import BREAKING_FOOTER, HEADER
from diffsage.services.commit_range import read_commits

logger = get_logger(__name__)

BREAKING = "Breaking changes"
FEATURES = "Features"
OTHER = "Other changes"
MAX_HIGHLIGHTS = 5

# Section title -> commit types, in the order readers need them. A team's own types get a
# section each, after these.
SECTIONS: dict[str, tuple[str, ...]] = {
    FEATURES: ("feat",),
    "Fixes": ("fix",),
    "Performance": ("perf",),
    "Reverts": ("revert",),
    "Documentation": ("docs",),
    "Maintenance": ("refactor", "style", "test", "build", "ci", "chore"),
}
_TITLE_FOR = {commit_type: title for title, types in SECTIONS.items() for commit_type in types}

# `git revert` names the commit it undoes in the body.
_REVERTED_COMMIT = re.compile(r"^This reverts commit (?P<hash>[0-9a-f]{7,40})\b", re.MULTILINE)
# A new footer, such as "Refs: #12" or "Fixes #12", ends the one before it.
_FOOTER = re.compile(r"^(?:[A-Za-z][A-Za-z-]*|BREAKING CHANGE)(?:: | #)\S")
_MERGE = re.compile(r"^Merge ")
_GIT_REVERT = re.compile(r'^Revert "(?P<subject>.+)"$')


def _breaking_note(lines: list[str]) -> str | None:
    """The text of the BREAKING CHANGE footer, which may run over several lines."""

    for index, line in enumerate(lines):
        if BREAKING_FOOTER.match(line):
            note = [line.split(": ", 1)[1].strip()]

            for following in lines[index + 1 :]:
                if not following.strip() or _FOOTER.match(following):
                    break
                note.append(following.strip())

            return " ".join(note)

    return None


def _without_reverted(commits: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Drop each commit that a later one in the range reverted, and the revert itself:
    together they change nothing in this release. A reverted revert brings it back."""

    gone: set[str] = set()

    for commit_hash, message in reversed(commits):
        match = _REVERTED_COMMIT.search(message)

        if commit_hash in gone or match is None:
            continue

        target = next((h for h, _message in commits if h.startswith(match["hash"])), None)

        if target is not None:
            gone |= {commit_hash, target}

    return [commit for commit in commits if commit[0] not in gone]


def _section_and_change(
    commit_hash: str, message: str, types: set[str]
) -> tuple[str, ReleaseChange]:
    lines = message.strip().splitlines() or ["(no message)"]
    header = lines[0].strip()
    note = _breaking_note(lines[1:])
    match = HEADER.match(header)
    commit_type = match["type"].lower() if match else None

    if match is None or commit_type not in types:
        # "Note: ..." looks like a type but is not one here: shown as it was written.
        revert = _GIT_REVERT.match(header)
        change = ReleaseChange(commit_hash, revert["subject"] if revert else header, None, note)
        return BREAKING if note else "Reverts" if revert else OTHER, change

    change = ReleaseChange(
        commit_hash,
        match["subject"].strip(),
        match["scope"].strip() if match["scope"] else None,
        note,
    )

    if note or match["breaking"]:
        return BREAKING, change

    return _TITLE_FOR.get(commit_type, commit_type.replace("-", " ").capitalize()), change


def _by_scope(changes: list[ReleaseChange]) -> tuple[ReleaseChange, ...]:
    """Changes to one scope together; scopes, and changes within one, oldest first."""

    scopes = list(dict.fromkeys(change.scope for change in changes))
    return tuple(sorted(changes, key=lambda change: scopes.index(change.scope)))


def group_changes(
    git_client: GitClient, revision_range: str, policy: CommitPolicy
) -> ReleaseChanges:
    """The commits in `revision_range` (base..head), grouped by their type."""

    commits = read_commits(git_client, revision_range)

    if not commits:
        raise GitError(
            f"There are no commits in {revision_range}. Put the older release first, such as "
            "v1.0.0..v1.1.0."
        )

    changes = [commit for commit in commits if not _MERGE.match(commit[1])]
    kept = _without_reverted(changes)
    types = {*_TITLE_FOR, *policy.types}
    sections: dict[str, list[ReleaseChange]] = {}

    for commit_hash, message in kept:
        title, change = _section_and_change(commit_hash, message, types)
        sections.setdefault(title, []).append(change)

    own_types = [title for title in sections if title not in (BREAKING, *SECTIONS, OTHER)]
    order = [BREAKING, *SECTIONS, *own_types, OTHER]

    logger.debug(
        "%d commits in %s: %d in the notes, %d merges, %d reverted.",
        len(commits),
        revision_range,
        len(kept),
        len(commits) - len(changes),
        len(changes) - len(kept),
    )

    return ReleaseChanges(
        revision_range,
        tuple(
            ReleaseSection(title, _by_scope(sections[title]))
            for title in order
            if title in sections
        ),
        merges=len(commits) - len(changes),
        reverted=len(changes) - len(kept),
    )


def markdown_changes(changes: ReleaseChanges) -> str:
    """The sections as Markdown. GitHub turns the short hashes into links."""

    parts = []

    for section in changes.sections:
        lines = [f"## {section.title}", ""]

        for change in section.changes:
            scope = f"**{change.scope}:** " if change.scope else ""
            lines.append(f"- {scope}{change.subject} ({change.short_hash})")

            if change.breaking_note:
                lines.append(f"  {change.breaking_note}")

        parts.append("\n".join(lines))

    return "\n\n".join(parts) + "\n" if parts else ""


def highlights(changes: ReleaseChanges) -> list[str]:
    """The main new features: one line for each of the topics (scopes) with the most of
    them, described by its first, which is normally the one that introduced it.

    Empty when that would only repeat the list of features.
    """

    features = next((s.changes for s in changes.sections if s.title == FEATURES), ())
    topics: dict[str, list[ReleaseChange]] = {}

    for change in features:
        # A feature without a scope is a topic of its own.
        topics.setdefault(change.scope or change.hash, []).append(change)

    if len(topics) < 2 or len(topics) == len(features) <= MAX_HIGHLIGHTS:
        return []

    # sorted() is stable: topics with equally many features stay oldest first.
    largest = sorted(topics.values(), key=len, reverse=True)[:MAX_HIGHLIGHTS]
    lines = []

    for first, *others in largest:
        scope = f"**{first.scope}:** " if first.scope else ""
        more = f" (and {len(others)} more)" if others else ""
        lines.append(f"{scope}{first.subject}{more}")

    return lines


def markdown_notes(
    changes: ReleaseChanges,
    *,
    title: str | None = None,
    overview: str | None = None,
    compatibility: tuple[str, ...] = (),
) -> str:
    """The release notes: title, Overview, Highlights, the sections, Compatibility. A
    part with nothing to say is left out."""

    if not changes.sections:
        return ""

    main = highlights(changes)
    parts = [
        f"# {title}" if title else "",
        f"## Overview\n\n{overview}" if overview else "",
        "## Highlights\n\n" + "\n".join(f"- {line}" for line in main) if main else "",
        markdown_changes(changes).rstrip("\n"),
        "## Compatibility\n\n" + "\n\n".join(compatibility) if compatibility else "",
    ]

    return "\n\n".join(part for part in parts if part) + "\n"
