"""README's coverage badge shows the threshold CI actually enforces."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
BADGE = re.compile(
    r"\[!\[Coverage at least (\d+)%\]\(https://img\.shields\.io/badge/coverage-%E2%89%A5(\d+)%25-"
)


def test_coverage_badge_matches_the_enforced_threshold() -> None:
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    threshold = settings["tool"]["coverage"]["report"]["fail_under"]

    match = BADGE.search((ROOT / "README.md").read_text(encoding="utf-8"))

    assert match is not None, "README.md has no coverage badge"
    assert int(match.group(1)) == int(match.group(2)) == threshold
