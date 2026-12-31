"""Pick the commits DiffSage is measured on, from local clones of public repositories.

    python scripts/evaluation_set.py <folder with the clones>

Writes evaluation/commits.json: which commits, not their code, which stays in the
clones. evaluation/README.md says how to clone them and how commits are chosen. The
choice is made by the rules below and never by hand, and the same history always gives
the same commits, so nobody can pick the ones DiffSage does well on.
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

from diffsage.exceptions import CommitMessageCheckError
from diffsage.parsers.commit_message_parser import check_commit_message
from diffsage.services.diff_sanitizer import LOCKFILES

OUTPUT = Path(__file__).resolve().parent.parent / "evaluation" / "commits.json"

# Recent, so that a model is less likely to have seen them in training; and with an end,
# so that a clone made later gives the same commits.
SINCE = "2026-01-01T00:00:00Z"
UNTIL = "2026-12-31T00:00:00Z"

# Changed lines, lockfiles aside: enough to describe, and small enough for a person to
# judge the message and for a local model to read.
MIN_LINES = 3
MAX_LINES = 400
MAX_FILES = 10

# charmcli copies settings into Charm's repositories.
_BOT = re.compile(r"\[bot\]|\bbot\b|github-actions|renovate|dependabot|charmcli", re.IGNORECASE)
# Only what the commit admits to: an unmarked AI message cannot be told apart.
_AI_WRITTEN = re.compile(
    r"co-authored-by:.*\b(?:claude|copilot|cursor|codex|gemini|devin|chatgpt|openai|anthropic|"
    r"aider|jules|trae|ai)\b|co-authored-by:.*\[bot\]|generated (?:with|by)|"
    # "Scope-risk:" is a line that an AI agent's commit template adds.
    r"assisted[ -]by:|ai-assisted|^scope-risk:",
    re.IGNORECASE | re.MULTILINE,
)
# GitHub adds the pull request number to a squashed commit; the person did not write it,
# and it would tell reviewers which message is the human one.
_PULL_REQUEST = re.compile(r"\s*\(#\d+\)$")


class EvaluationSetError(Exception):
    """The set cannot be made; the message says what to fix."""


@dataclass(frozen=True, slots=True)
class Repository:
    name: str
    language: str
    count: int


# Public, permissively licensed, each in another language, and written by people who
# follow Conventional Commits, so their messages can be compared with DiffSage's.
REPOSITORIES = (
    Repository("commitizen-tools/commitizen", "Python", 12),
    Repository("charmbracelet/bubbletea", "Go", 13),
    Repository("orhun/git-cliff", "Rust", 12),
    Repository("vitejs/vite", "TypeScript", 13),
)


@dataclass(frozen=True, slots=True)
class EvaluationCommit:
    repository: str
    language: str
    commit: str
    # The first line as its author wrote it, without the pull request number.
    human_subject: str
    files: int
    lines: int


def _log(clone: Path) -> str:
    try:
        return subprocess.run(
            [
                "git",
                "log",
                # No merges, and no commit without a parent: the oldest commit of a
                # shallow clone has none, and would look as if it added every file.
                "--min-parents=1",
                "--max-parents=1",
                # Plain --since stops at the first older commit, hiding any behind it.
                f"--since-as-filter={SINCE}",
                f"--until={UNTIL}",
                "--numstat",
                "--format=%x1e%H%x1f%an <%ae>%x1f%B%x1f",
            ],
            cwd=clone,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise EvaluationSetError(
            f"No usable clone at {clone}. evaluation/README.md has the commands to make it."
        ) from error


def _size(numstat: str) -> tuple[int, int]:
    """(files, changed lines), lockfiles aside. Binary files count as no lines."""

    files = lines = 0

    for row in numstat.strip().splitlines():
        added, removed, path = row.split("\t", 2)

        if PurePosixPath(path).name.lower() not in LOCKFILES:
            files += 1
            lines += sum(int(count) for count in (added, removed) if count.isdigit())

    return files, lines


def _written_by_a_person(author: str, message: str) -> bool:
    return not _BOT.search(author) and not _AI_WRITTEN.search(message)


def _subject(message: str) -> str | None:
    """The first line of a Conventional Commit that describes a change of its own."""

    try:
        parsed = check_commit_message(message).message
    except CommitMessageCheckError:
        return None

    # None for messages Git wrote. Releases and dependency updates say nothing a diff
    # reader has to work out.
    if parsed is None or (parsed.scope or "").startswith(("deps", "release")):
        return None
    if parsed.type == "chore" and re.match(r"(?:release|bump)\b|v?\d+\.\d+", parsed.subject):
        return None

    return _PULL_REQUEST.sub("", parsed.header)


def candidates(clone: Path, repository: Repository) -> list[EvaluationCommit]:
    """Every commit of the clone that the rules allow."""

    found = []

    for record in _log(clone).split("\x1e")[1:]:
        commit, author, message, numstat = record.split("\x1f")
        files, lines = _size(numstat)
        subject = _subject(message)

        if (
            subject is not None
            and _written_by_a_person(author, message)
            and 1 <= files <= MAX_FILES
            and MIN_LINES <= lines <= MAX_LINES
        ):
            found.append(
                EvaluationCommit(
                    repository.name, repository.language, commit, subject, files, lines
                )
            )

    return found


def pick(clone: Path, repository: Repository) -> list[EvaluationCommit]:
    """`repository.count` of its candidates, in an order that depends on nothing but
    their hashes: as good as random, and the same every time."""

    found = candidates(clone, repository)

    if len(found) < repository.count:
        raise EvaluationSetError(
            f"{repository.name} has {len(found)} usable commits; {repository.count} are needed."
        )

    return sorted(found, key=lambda c: hashlib.sha256(c.commit.encode()).hexdigest())[
        : repository.count
    ]


def main(argv: list[str] | None = None, output: Path = OUTPUT) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("clones", type=Path, help="The folder that holds the clones.")
    clones = parser.parse_args(argv).clones
    chosen: list[EvaluationCommit] = []

    try:
        for repository in REPOSITORIES:
            picked = pick(clones / repository.name.split("/")[1], repository)
            print(f"{repository.name}: {len(picked)} commits")
            chosen += picked
    except EvaluationSetError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    output.write_text(
        json.dumps([asdict(commit) for commit in chosen], indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"{len(chosen)} commits written to {output.name}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
