"""The README's results are the measured ones: evaluation/results/*.json."""

import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent


def test_the_readme_shows_the_measured_numbers() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## How Well It Works", 1)[1].split("\n---", 1)[0]
    shown = dict(re.findall(r"^\| `([^`]+)`[^|]*\| (.+) \|$", section, re.M))
    measured = {}

    for path in (ROOT / "evaluation" / "results").glob("*.json"):
        saved = json.loads(path.read_text(encoding="utf-8"))
        results = saved["results"]
        seconds = [entry["seconds"] for entry in results]
        share = sum(entry["follows_rules"] for entry in results) / len(results)
        measured[saved["model"]] = (
            f"{share:.0%} | {statistics.median(seconds):.1f} s | {max(seconds):.1f} s"
        )

    assert shown == measured
