"""Build the showcase site into _site/.

    python scripts/build_site.py
    python scripts/build_site.py --examples <folder with the evaluation's clones>

The pages in site/ hold placeholders ({{name}}). Every number, date and example that fills
them comes from the repository's own files, so the site cannot disagree with the README.
The checker page runs DiffSage's real code: its source is packed into diffsage.zip.

`--examples` writes site/examples.json again: the two smallest changes of each project in
the evaluation set. It needs the clones, so its result is committed and the build only
reads it.
"""

import argparse
import ast
import html
import json
import re
import shutil
import statistics
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUTPUT = ROOT / "_site"
EVALUATION = ROOT / "evaluation"
EXAMPLES = SITE / "examples.json"
REPOSITORY = "https://github.com/GunithaR/DiffSage"

HUMAN = "human"
PER_PROJECT = 2
# The licenses the excerpts are shown under.
LICENSES = {
    "commitizen-tools/commitizen": "MIT",
    "charmbracelet/bubbletea": "MIT",
    "orhun/git-cliff": "MIT or Apache-2.0",
    "vitejs/vite": "MIT",
}


class SiteError(Exception):
    """The site cannot be built; the message says why."""


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


# --- Examples ---


def _changed_lines(diff: str) -> int:
    return sum(
        line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
        for line in diff.splitlines()
    )


def _diff(clone: Path, commit: str) -> str:
    """The change with two lines around it, without Git's technical lines."""

    result = subprocess.run(
        ["git", "show", "--format=", "-U2", "--no-ext-diff", "--no-textconv", "--no-color", commit],
        cwd=clone,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    if result.returncode != 0:
        raise SiteError(f"Cannot read {commit[:8]} in {clone}: {result.stderr.strip()}")

    return "\n".join(
        line
        for line in result.stdout.splitlines()
        if not line.startswith(("diff --git ", "index ", "--- "))
    )


def choose_examples(clones: Path) -> list[dict[str, Any]]:
    """The smallest changes of each project: short enough to read, and not chosen by how
    well DiffSage did."""

    found: dict[str, list[dict[str, Any]]] = {}

    for commit in _read_json(EVALUATION / "commits.json"):
        diff = _diff(clones / commit["repository"].split("/")[1], commit["commit"])
        found.setdefault(commit["repository"], []).append(
            {
                "repository": commit["repository"],
                "language": commit["language"],
                "commit": commit["commit"],
                "lines": _changed_lines(diff),
                "diff": diff,
            }
        )

    return [
        example
        for project in found.values()
        for example in sorted(project, key=lambda e: (len(e["diff"].splitlines()), e["commit"]))[
            :PER_PROJECT
        ]
    ]


# --- The parts of the pages ---


def _models() -> list[tuple[str, dict[str, Any]]]:
    """(name used in reviews.json, saved results) of every model measured, best first."""

    models = [(path.stem, _read_json(path)) for path in (EVALUATION / "results").glob("*.json")]
    return sorted(models, key=lambda model: -_accepted(model[0], "whole"))


def _accepted(source: str, answer: str) -> float:
    own = [j[answer] for j in _read_json(EVALUATION / "reviews.json") if j["source"] == source]
    return own.count("yes") / len(own)


def _verdict(answer: str) -> str:
    return "Accepted" if answer == "yes" else f"Refused: {answer}"


def _results() -> str:
    """One card per author: the share accepted, and a dot for every commit."""

    answers = {source: ("whole", model["model"], "own") for source, model in _models()}
    answers[HUMAN] = ("first_line", "People, first line only", "other")
    cards = []

    for source, (answer, name, kind) in answers.items():
        judged = [j for j in _read_json(EVALUATION / "reviews.json") if j["source"] == source]
        dots = "".join(
            f"<i{' class=y' if j[answer] == 'yes' else ''} "
            f'data-message="{html.escape(j["message"].splitlines()[0])}" '
            f'data-verdict="{html.escape(_verdict(j[answer]))}"></i>'
            for j in sorted(judged, key=lambda j: j[answer] != "yes")
        )
        cards.append(
            (
                _accepted(source, answer),
                f'<article class="panel result {kind}"><span>{html.escape(name)}</span>'
                f"<b>{_accepted(source, answer):.0%}</b>"
                f'<div class=grain aria-hidden="true">{dots}</div></article>',
            )
        )

    return "\n".join(card for _, card in sorted(cards, key=lambda card: -card[0]))


def _speed_rows() -> str:
    rows = []

    for _, model in _models():
        seconds = [entry["seconds"] for entry in model["results"]]
        good = sum(entry["follows_rules"] for entry in model["results"]) / len(seconds)
        rows.append(
            f"<tr><th scope=row>{html.escape(model['model'])}</th><td>{good:.0%}</td>"
            f"<td>{statistics.median(seconds):.1f} s</td><td>{max(seconds):.1f} s</td></tr>"
        )

    return "\n".join(rows)


def _changed_files(diff: str) -> str:
    first, *others = [
        line.removeprefix("+++ b/").rpartition("/")[2]
        for line in diff.splitlines()
        if line.startswith("+++ ")
    ]
    return first + (f" and {len(others)} more files" if others else "")


def _diff_html(diff: str) -> str:
    kinds = {"+": "add", "-": "del", "@": "at"}
    lines = []

    for line in diff.splitlines():
        kind = "file-name" if line.startswith("+++ ") else kinds.get(line[:1], "")
        text = line.removeprefix("+++ b/") if kind == "file-name" else line
        lines.append(f'<span class="{kind}">{html.escape(text) or " "}</span>')

    return "".join(lines)


def _examples_html(names: dict[str, str]) -> str:
    reviews = _read_json(EVALUATION / "reviews.json")
    parts = []

    for example in _read_json(EXAMPLES):
        messages = []

        for source, name in names.items():
            judged = next(
                j for j in reviews if j["commit"] == example["commit"] and j["source"] == source
            )
            verdict = judged["first_line"] if source == HUMAN else judged["whole"]
            good = verdict == "yes"
            subject, *body = judged["message"].splitlines()
            rest = "\n".join(body).strip()
            messages.append(
                f"<li><h4>{html.escape(name)}</h4><p class=message>{html.escape(subject)}</p>"
                + (f"<pre class=body>{html.escape(rest)}</pre>" if rest else "")
                + f'<p class="verdict {"good" if good else "bad"}">'
                + f"{html.escape(_verdict(verdict))}</p></li>"
            )

        repository = example["repository"]
        url = f"https://github.com/{repository}"
        changed = _changed_files(example["diff"])
        project = html.escape(repository.split("/")[1])
        parts.append(
            f'<article class="panel example" data-project="{project}" '
            f'data-file="{html.escape(changed)}"><div><h3>{project} '
            f"<span>{html.escape(example['language'])}, {example['lines']} lines changed in "
            f"{html.escape(changed)}</span></h3><pre class=diff tabindex=0>"
            f"{_diff_html(example['diff'])}</pre><p class=source>"
            f'<a href="{url}/commit/{example["commit"]}">See the commit</a>. '
            f"Code by the authors of {html.escape(repository)}, "
            f"{html.escape(LICENSES[repository])} license.</p></div>"
            f"<ul class=messages>{''.join(messages)}</ul></article>"
        )

    return "\n".join(parts)


def _decisions() -> str:
    items = []

    for path in sorted((ROOT / "docs" / "adrs").glob("ADR-*.md")):
        title = path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        title = re.sub(r"^ADR[- ]?\d+\s*[:\-–—]\s*", "", title)
        items.append(
            f'<li><a href="{REPOSITORY}/blob/main/docs/adrs/{path.name}">'
            f"{html.escape(title)}</a></li>"
        )

    return "\n".join(items)


def _history() -> str:
    """DiffSage's own last feature branches, drawn as GitHub's network graph draws them."""

    top, turn, step = 60, 18, 30
    x = 90
    lines, dots, labels = [], [], []

    for index, branch in enumerate(_read_json(SITE / "history.json")):
        lane = top + 74 + 66 * (index % 3)
        first = x + 2 * turn + 14
        last = first + step * (branch["commits"] - 1)
        end = last + 14 + 2 * turn
        color = f"c{index % 5 + 1}"
        lines.append(
            f'<path class="strand {color}" pathLength="1" style="--wait:{index * 0.18:.2f}s" '
            f'd="M{x} {top}a{turn} {turn} 0 0 1 {turn} {turn}V{lane - turn}'
            f"a{turn} {turn} 0 0 0 {turn} {turn}H{last + 14}a{turn} {turn} 0 0 0 {turn} -{turn}"
            f'V{top + turn}a{turn} {turn} 0 0 1 {turn} -{turn}"/>'
        )
        dots += [
            f'<circle class="commit {color}" cx="{first + step * n}" cy="{lane}" r="6"/>'
            for n in range(branch["commits"])
        ]
        dots.append(f'<circle class="commit on-main" cx="{end}" cy="{top}" r="8"/>')
        labels.append(
            f'<a href="{REPOSITORY}/pull/{branch["pull_request"]}"><text x="{first - 6}" '
            f'y="{lane + 27}">{html.escape(branch["branch"])}</text></a>'
        )

        if "released" in branch:
            labels.append(
                f'<text class="tag" x="{end + 17}" y="{top - 22}">{branch["released"]}</text>'
            )

        x = end + 34

    return (
        f'<svg class="history-graph" viewBox="0 0 {x + 60} 300" width="{x + 60}" height="300">'
        f'<path class="strand trunk" d="M0 {top}H{x + 60}"/>{"".join(lines + dots + labels)}</svg>'
    )


def _count_tests() -> int:
    """The test functions in tests/. pytest runs more: some run with several inputs."""

    return sum(
        isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test_")
        for path in (ROOT / "tests").rglob("test_*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
    )


def _match(pattern: str, text: str, what: str) -> str:
    found = re.search(pattern, text)

    if found is None:
        raise SiteError(f"The README no longer says {what}.")

    return found.group(1)


def values() -> dict[str, str]:
    """What fills each placeholder, as HTML."""

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    names = {HUMAN: "Written by a person"}
    names |= {source: f"DiffSage with {model['model']}" for source, model in _models()}
    commits = _read_json(EVALUATION / "commits.json")
    tests = _count_tests()

    return {
        "action": _match(r"uses: (GunithaR/DiffSage@v[\d.]+)", readme, "which action to use"),
        "bars": _results(),
        "commits": str(len(commits)),
        "coverage": str(project["tool"]["coverage"]["report"]["fail_under"]),
        "decisions": _decisions(),
        "examples": _examples_html(names),
        "history": _history(),
        "measured": _match(r"Measured on (\d+ \w+ \d{4})", readme, "when it was measured"),
        "projects": str(len({commit["repository"] for commit in commits})),
        "repository": REPOSITORY,
        "scene": (SITE / "scene.svg").read_text(encoding="utf-8"),
        "speed": _speed_rows(),
        "tests": f"{tests:,}",
    }


# --- The site ---


def fill(page: str, filled: dict[str, str]) -> str:
    def value(match: re.Match[str]) -> str:
        if match.group(1) not in filled:
            raise SiteError(f"Nothing fills {match.group(0)}.")

        return filled[match.group(1)]

    return re.sub(r"\{\{(\w+)\}\}", value, page)


def pack_source(path: Path) -> None:
    """DiffSage's source, for the checker that runs in the browser."""

    source = ROOT / "src"

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in sorted((source / "diffsage").rglob("*.py")):
            archive.write(file, file.relative_to(source).as_posix())


def build(output: Path) -> None:
    if output.exists():
        shutil.rmtree(output)

    output.mkdir(parents=True)
    filled = values()

    for page in SITE.glob("*.html"):
        _write(output / page.name, fill(page.read_text(encoding="utf-8"), filled))

    for name in ("style.css", "site.js", "check.py", "demo-still.png"):
        shutil.copy(SITE / name, output / name)

    shutil.copy(ROOT / "docs" / "demo" / "demo.gif", output / "demo.gif")
    pack_source(output / "diffsage.zip")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--examples", type=Path, metavar="CLONES")
    given = parser.parse_args(argv)

    try:
        if given.examples is not None:
            examples = choose_examples(given.examples.resolve())
            _write(EXAMPLES, json.dumps(examples, indent=2, ensure_ascii=False) + "\n")
            print(f"{len(examples)} examples written to {EXAMPLES.relative_to(ROOT)}")
            return 0

        build(OUTPUT)
    except SiteError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"Built {OUTPUT.name}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
