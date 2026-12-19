"""Decide which CI jobs a change needs.

    python scripts/ci_changes.py <base-commit> <head-commit>

Prints `code=true` or `code=false` (and appends it to $GITHUB_OUTPUT when set):

- code=false: every changed file is documentation. CI then runs one quick job, the
  tests that read documentation plus the package build, instead of the full matrix.
- code=true: anything else changed, or the changes could not be listed. The full
  matrix runs. When in doubt this is the answer, so a mistake here costs time,
  never a skipped test.

A change made only of DOCS_NOT_READ files never reaches this script: the workflow's
paths-ignore (which a test keeps equal to that list) skips CI altogether.
"""

import os
import subprocess
import sys

# Read by tests or by the package build: a change to them runs the quick job.
#   README.md          test_exit_codes, test_coverage_badge, test_readme_settings,
#                      e2e/test_hook_managers_e2e;
#                      the PyPI page (build)
#   docs/automation.md test_automation_contract
#   docs/changelog.md  tests/scripts/test_release_notes
DOCS_READ_BY_TESTS = ("README.md", "docs/automation.md", "docs/changelog.md")

# Read by nothing; ci.yml's paths-ignore must list exactly these.
DOCS_NOT_READ = (
    "docs/adrs/**",
    "docs/architecture.md",
    "docs/conventions.md",
    "docs/vision.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    ".github/ISSUE_TEMPLATE/**",
    # Read by `diffsage pr` when it drafts a pull request for this repository, not by tests.
    ".github/pull_request_template.md",
)

# A git SHA of zeros: GitHub's "before" for a push that created the branch.
NO_COMMIT = "0" * 40


def is_documentation(path: str) -> bool:
    if path in DOCS_READ_BY_TESTS:
        return True

    for pattern in DOCS_NOT_READ:
        if pattern.endswith("/**"):
            if path.startswith(pattern.removesuffix("**")):
                return True
        elif path == pattern:
            return True

    return False


def needs_full_ci(changed: list[str]) -> bool:
    """True unless every changed file is documentation. No files means unknown: True."""

    return not changed or not all(is_documentation(path) for path in changed)


def changed_files(base: str, head: str) -> list[str] | None:
    """Files changed between two commits, or None if Git cannot tell."""

    if not base or base == NO_COMMIT:
        return None

    result = subprocess.run(
        ["git", "diff", "--name-only", base, head],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    if result.returncode != 0:
        print(f"Could not list the changes: {result.stderr.strip()}", file=sys.stderr)
        return None

    return [line for line in result.stdout.splitlines() if line]


def main(argv: list[str] | None = None) -> int:
    base, head = (argv if argv is not None else sys.argv[1:])[:2]
    changed = changed_files(base, head)
    full = changed is None or needs_full_ci(changed)

    for path in changed or []:
        print(f"  {'doc ' if is_documentation(path) else 'code'}  {path}", file=sys.stderr)

    line = f"code={'true' if full else 'false'}"
    print(line)

    output = os.environ.get("GITHUB_OUTPUT")

    if output:
        with open(output, "a", encoding="utf-8") as file:
            file.write(line + "\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
