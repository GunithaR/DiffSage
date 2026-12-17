"""scripts/release_notes.py: the GitHub Release notes written for each tag."""

import re
import tomllib
from pathlib import Path

import pytest

from scripts.release_notes import (
    ROOT,
    ReleaseNotesError,
    changelog_section,
    main,
    notes_from_changelog,
    python_versions,
    release_notes,
)

CHANGELOG = """# Changelog

## [Unreleased]

- Not released yet.

## [1.7.0] - 2026-12-20

Hooks and team rules.

### Upgrade notes

- `ask` was removed.

### Added

- `--verbose`.

## [1.6.0] - 2026-12-14

### Fixed

- A crash.
"""


def project(root: Path, changelog: str = CHANGELOG, requires_python: str = ">=3.12") -> Path:
    (root / "docs").mkdir()
    (root / "docs" / "changelog.md").write_text(changelog, encoding="utf-8")
    (root / "pyproject.toml").write_text(
        f'[project]\nrequires-python = "{requires_python}"\n', encoding="utf-8"
    )
    return root


def test_section_is_the_text_up_to_the_next_version() -> None:
    assert changelog_section(CHANGELOG, "1.7.0") == (
        "Hooks and team rules.\n\n### Upgrade notes\n\n- `ask` was removed.\n\n"
        "### Added\n\n- `--verbose`."
    )


def test_the_last_section_runs_to_the_end_of_the_file() -> None:
    assert changelog_section(CHANGELOG, "1.6.0") == "### Fixed\n\n- A crash."


def test_compare_links_at_the_end_are_not_part_of_the_last_section() -> None:
    changelog = CHANGELOG + "\n[1.6.0]: https://github.com/o/r/compare/v1.5.0...v1.6.0\n"

    assert changelog_section(changelog, "1.6.0") == "### Fixed\n\n- A crash."


def test_every_version_links_to_its_changes() -> None:
    """Each heading of docs/changelog.md links to the comparison with the version before,
    and [Unreleased] to everything since the latest release, so a release cannot forget
    its link."""

    changelog = (ROOT / "docs" / "changelog.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## \[([^\]]+)\]", changelog, re.MULTILINE)
    links = dict(re.findall(r"^\[([^\]]+)\]: (\S+)$", changelog, re.MULTILINE))
    base = "https://github.com/GunithaR/Diffsage/compare/"

    assert headings[0] == "Unreleased"
    assert links["Unreleased"] == f"{base}v{headings[1]}...HEAD"
    for version, previous in zip(headings[1:], [*headings[2:], "1.0.0"], strict=True):
        assert links.get(version) == f"{base}v{previous}...v{version}", version
    assert set(links) == set(headings)


def test_a_version_is_matched_exactly() -> None:
    """1.6.0 must not match a heading for 1.6.01, nor "1x6x0" through a regex dot."""

    with pytest.raises(ReleaseNotesError, match="no section for 1.6"):
        changelog_section("## [1.6.01] - 2026-01-01\n\n- x\n## [1x6x0]\n", "1.6.0")


def test_notes_follow_the_release_notes_format() -> None:
    notes = notes_from_changelog(changelog_section(CHANGELOG, "1.7.0"), "1.7.0", ">=3.12")

    assert notes == (
        "## Overview\n\nHooks and team rules.\n\n"
        "## Upgrade notes\n\n- `ask` was removed.\n\n"
        "## Added\n\n- `--verbose`.\n\n"
        "## Compatibility\n\nRequires Python 3.12 or newer.\n\n"
        "Install with `pipx install diffsage==1.7.0`, or upgrade with `pipx upgrade diffsage`.\n"
    )


def test_a_section_without_an_introduction_has_no_overview() -> None:
    notes = notes_from_changelog("### Fixed\n\n- A crash.", "1.6.0", ">=3.12")

    assert notes.startswith("## Fixed\n\n- A crash.\n\n## Compatibility")


def test_an_empty_section_stops_the_release() -> None:
    with pytest.raises(ReleaseNotesError, match="section for 1.8.0 is empty"):
        notes_from_changelog("", "1.8.0", ">=3.12")


@pytest.mark.parametrize(
    ("requires_python", "words"),
    [
        (">=3.12", "Python 3.12 or newer"),
        (">=3.12,<3.13", "Python 3.12 or newer, before 3.13"),
        ("==3.12.*", "Python ==3.12.*"),
    ],
)
def test_python_versions_in_words(requires_python, words) -> None:
    assert python_versions(requires_python) == words


def test_release_notes_are_built_from_the_changelog(tmp_path) -> None:
    title, notes = release_notes("v1.7.0", project(tmp_path))

    assert title == "DiffSage v1.7.0"
    assert notes.startswith("## Overview\n\nHooks and team rules.")


def test_hand_written_notes_win(tmp_path) -> None:
    root = project(tmp_path)
    (root / "docs" / "releases").mkdir()
    (root / "docs" / "releases" / "v1.7.0.md").write_text(
        "# DiffSage v1.7.0 – Hooks\n\n## Overview\n\nWritten by hand.\n", encoding="utf-8"
    )

    assert release_notes("v1.7.0", root) == (
        "DiffSage v1.7.0 – Hooks",
        "## Overview\n\nWritten by hand.\n",
    )


def test_hand_written_notes_need_a_title_line(tmp_path) -> None:
    root = project(tmp_path)
    (root / "docs" / "releases").mkdir()
    (root / "docs" / "releases" / "v1.7.0.md").write_text("Just notes.\n", encoding="utf-8")

    with pytest.raises(ReleaseNotesError, match="must start with '# <title>'"):
        release_notes("v1.7.0", root)


def test_main_writes_the_notes_and_prints_the_title(tmp_path, capsys, monkeypatch) -> None:
    (tmp_path / "repo").mkdir()
    monkeypatch.setattr("scripts.release_notes.ROOT", project(tmp_path / "repo"))
    notes = tmp_path / "notes.md"

    assert main(["v1.7.0", "--notes", str(notes)]) == 0

    assert capsys.readouterr().out == "DiffSage v1.7.0\n"
    assert notes.read_text(encoding="utf-8").startswith("## Overview")


def test_main_fails_with_a_message_when_the_section_is_missing(
    tmp_path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr("scripts.release_notes.ROOT", project(tmp_path))
    notes = tmp_path / "notes.md"

    assert main(["v1.8.0", "--notes", str(notes)]) == 1

    assert "no section for 1.8.0" in capsys.readouterr().err
    assert not notes.exists()


def test_the_current_version_has_release_notes() -> None:
    """Checked on every PR, so a version bump without a changelog section fails CI
    instead of failing the release after the tag is pushed."""

    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]

    title, notes = release_notes(f"v{version}")

    assert title
    assert "## Compatibility" in notes
