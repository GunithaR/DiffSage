"""Write the GitHub Release notes for a tag, in the project's release-notes format.

    python scripts/release_notes.py v1.7.0 --notes notes.md

Prints the release title and writes the notes. Hand-written notes win: if
docs/releases/<tag>.md exists, its first line ("# <title>") is the title and the rest
is the notes. Otherwise they are built from the version's section in docs/changelog.md:

    ## Overview        the paragraph under the version heading
    ## Upgrade notes   ┐
    ## Added           │ the changelog's own subsections, in order
    ## Changed / ...   ┘
    ## Compatibility   the supported Python versions and how to install

Exits with an error, so the release stops before anything is published, when the
changelog has no section for the version or the section is empty.
"""

import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

_SUBSECTION = re.compile(r"^### (?P<title>.+)$")
# "[1.6.0]: https://github.com/.../compare/v1.5.0...v1.6.0", one per version.
_LINK_DEFINITION = re.compile(r"^\[[^\]]+\]: \S+\n?", re.MULTILINE)


class ReleaseNotesError(Exception):
    """The notes cannot be written; the message says what to fix."""


def changelog_section(changelog: str, version: str) -> str:
    """The text under `## [version]`, up to the next version heading."""

    heading = re.compile(rf"^## \[{re.escape(version)}\][^\n]*$", re.MULTILINE)
    match = heading.search(changelog)

    if match is None:
        raise ReleaseNotesError(
            f"docs/changelog.md has no section for {version}. Add '## [{version}] - "
            "<date>' (move the [Unreleased] entries into it), then tag again."
        )

    following = re.compile(r"^## \[", re.MULTILINE).search(changelog, match.end())
    end = following.start() if following else len(changelog)
    section = changelog[match.end() : end]

    # The compare links at the end of the file belong to no section.
    return _LINK_DEFINITION.sub("", section).strip()


def python_versions(requires_python: str) -> str:
    """`requires-python` in words: ">=3.12" is "Python 3.12 or newer"."""

    lower = upper = None

    for specifier in requires_python.replace(" ", "").split(","):
        if specifier.startswith(">="):
            lower = specifier.removeprefix(">=")
        elif specifier.startswith("<"):
            upper = specifier.removeprefix("<")

    if lower and upper:
        return f"Python {lower} or newer, before {upper}"
    if lower:
        return f"Python {lower} or newer"

    return f"Python {requires_python}"


def notes_from_changelog(section: str, version: str, requires_python: str) -> str:
    """The changelog section in release-notes form (see the module docstring)."""

    overview: list[str] = []
    body: list[str] = []
    in_subsection = False

    for line in section.splitlines():
        subsection = _SUBSECTION.match(line)

        if subsection:
            in_subsection = True
            body.append(f"## {subsection['title']}")
        elif in_subsection:
            body.append(line)
        else:
            overview.append(line)

    overview_text = "\n".join(overview).strip()
    body_text = "\n".join(body).strip()

    if not overview_text and not body_text:
        raise ReleaseNotesError(f"The changelog section for {version} is empty.")

    parts = []

    if overview_text:
        parts.append(f"## Overview\n\n{overview_text}")
    if body_text:
        parts.append(body_text)

    parts.append(
        "## Compatibility\n\n"
        f"Requires {python_versions(requires_python)}.\n\n"
        f"Install with `pipx install diffsage=={version}`, or upgrade with "
        "`pipx upgrade diffsage`."
    )

    return "\n\n".join(parts) + "\n"


def release_notes(tag: str, root: Path | None = None) -> tuple[str, str]:
    """(title, notes) for `tag`, such as v1.7.0, from the project at `root`."""

    root = root or ROOT
    version = tag.removeprefix("v")
    hand_written = root / "docs" / "releases" / f"{tag}.md"

    if hand_written.exists():
        first, _, rest = hand_written.read_text(encoding="utf-8").partition("\n")

        if not first.startswith("# ") or not rest.strip():
            raise ReleaseNotesError(
                f"{hand_written.relative_to(root)} must start with '# <title>' followed "
                "by the notes."
            )

        return first.removeprefix("# ").strip(), rest.strip() + "\n"

    changelog = (root / "docs" / "changelog.md").read_text(encoding="utf-8")
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]

    notes = notes_from_changelog(
        changelog_section(changelog, version), version, project["requires-python"]
    )

    return f"DiffSage {tag}", notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("tag", help="The release tag, such as v1.7.0.")
    parser.add_argument("--notes", type=Path, required=True, help="File to write the notes to.")
    arguments = parser.parse_args(argv)

    try:
        title, notes = release_notes(arguments.tag)
    except ReleaseNotesError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    arguments.notes.write_text(notes, encoding="utf-8")
    print(title)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
