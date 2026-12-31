"""The results shown are the measured ones: evaluation/results/*.json and reviews.json."""

import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).parent.parent.parent
EVALUATION = ROOT / "evaluation"


def _accepted(source: str, answer: str) -> str:
    judgements = json.loads((EVALUATION / "reviews.json").read_text(encoding="utf-8"))
    own = [judgement[answer] for judgement in judgements if judgement["source"] == source]
    return f"{own.count('yes') / len(own):.0%}"


def test_the_readme_shows_the_measured_numbers() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## How Well It Works", 1)[1].split("\n---", 1)[0]
    shown = dict(re.findall(r"^\| `([^`]+)`[^|]*\| (.+) \|$", section, re.M))
    measured = {}

    for path in (EVALUATION / "results").glob("*.json"):
        saved = json.loads(path.read_text(encoding="utf-8"))
        results = saved["results"]
        seconds = [entry["seconds"] for entry in results]
        share = sum(entry["follows_rules"] for entry in results) / len(results)
        measured[saved["model"]] = (
            f"{share:.0%} | {_accepted(path.stem, 'whole')} | "
            f"{statistics.median(seconds):.1f} s | {max(seconds):.1f} s"
        )

    assert shown == measured
    assert f"accepted {_accepted('human', 'first_line')} of the first lines" in section


def test_the_evaluation_page_shows_the_judgements() -> None:
    page = (EVALUATION / "README.md").read_text(encoding="utf-8")

    for path in (EVALUATION / "results").glob("*.json"):
        model = json.loads(path.read_text(encoding="utf-8"))["model"]
        first, whole = _accepted(path.stem, "first_line"), _accepted(path.stem, "whole")
        assert f"| `{model}` | {first} | {whole} |" in page

    assert f"| a person | {_accepted('human', 'first_line')} | not judged |" in page
