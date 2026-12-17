"""scripts/ci_changes.py: which CI jobs a change needs."""

import re
from pathlib import Path

import pytest

from scripts.ci_changes import (
    DOCS_NOT_READ,
    DOCS_READ_BY_TESTS,
    NO_COMMIT,
    changed_files,
    is_documentation,
    main,
    needs_full_ci,
)
from tests.helpers import run_git

ROOT = Path(__file__).parent.parent.parent
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("changed", "full"),
    [
        (["README.md"], False),
        (["README.md", "docs/automation.md", "docs/changelog.md"], False),
        (["README.md", "docs/adrs/ADR-012-positioning.md"], False),
        (["README.md", "src/diffsage/cli.py"], True),
        (["docs/new-guide.md"], True),  # in no list yet: run everything
        (["src/README.md"], True),  # only the repository's own README is documentation
        ([".github/workflows/ci.yml"], True),
        (["scripts/ci_changes.py"], True),
        ([], True),  # nothing listed: unknown, run everything
    ],
)
def test_only_documentation_skips_the_full_matrix(changed, full) -> None:
    assert needs_full_ci(changed) is full


def test_a_folder_pattern_matches_only_inside_the_folder() -> None:
    assert is_documentation("docs/adrs/ADR-001-src-layout.md")
    assert not is_documentation("docs/adrs-old.md")


def commit_readme(repo: Path) -> str:
    """Commit a README and return the commit before it."""

    base = run_git(["rev-parse", "HEAD"], repo).stdout.strip()
    (repo / "README.md").write_text("# Hello\n")
    run_git(["add", "README.md"], repo)
    run_git(["commit", "-m", "docs: add readme"], repo)
    return base


def test_changes_are_listed_from_git(git_repo) -> None:
    base = commit_readme(git_repo)

    assert changed_files(base, "HEAD") == ["README.md"]


@pytest.mark.usefixtures("git_repo")
@pytest.mark.parametrize("base", ["", NO_COMMIT, "not-a-commit"])
def test_unknown_changes_run_everything(base, capsys, monkeypatch, tmp_path) -> None:
    output = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    assert main([base, "HEAD"]) == 0

    assert capsys.readouterr().out == "code=true\n"
    assert output.read_text(encoding="utf-8") == "code=true\n"


def test_a_documentation_change_runs_the_quick_job(git_repo, capsys, monkeypatch) -> None:
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    base = commit_readme(git_repo)

    main([base, "HEAD"])

    captured = capsys.readouterr()
    assert captured.out == "code=false\n"
    assert "doc   README.md" in captured.err


def test_ci_paths_ignore_lists_exactly_the_docs_nothing_reads() -> None:
    block = CI.split("paths-ignore: &docs-only\n", 1)[1].split("\n  pull_request:", 1)[0]
    listed = re.findall(r'^ +- "([^"]+)"$', block, re.MULTILINE)

    assert tuple(listed) == DOCS_NOT_READ


def test_no_ignored_doc_is_read_by_a_test() -> None:
    assert not set(DOCS_READ_BY_TESTS) & set(DOCS_NOT_READ)
    assert all((ROOT / path).exists() for path in DOCS_READ_BY_TESTS)


def test_the_docs_job_runs_every_test_that_reads_the_repository() -> None:
    """A test that opens a file of the repository itself (through its root) may read
    documentation, so the quick docs job must run it."""

    docs_job = CI.split("\n  docs:\n", 1)[1].split("\n  quality:\n", 1)[0]
    command = docs_job.split("run: >-", 1)[1].split("\n\n", 1)[0].split()
    reading_the_repository = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "tests").rglob("test_*.py")
        if re.search(r"Path\(__file__\)\.parent\.parent|\bROOT\b", path.read_text(encoding="utf-8"))
    }

    assert reading_the_repository  # the search itself still finds them
    for test_file in reading_the_repository:
        covered = test_file in command or any(
            test_file.startswith(folder + "/") for folder in command
        )
        assert covered, f"{test_file} reads the repository; add it to the docs job"
