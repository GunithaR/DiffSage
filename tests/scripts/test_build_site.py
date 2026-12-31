"""scripts/build_site.py: the showcase site says what the repository says."""

import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

from scripts import build_site
from scripts.build_site import SiteError, build, choose_examples, fill
from tests.helpers import init_git_repo_with_initial_commit, run_git

ROOT = Path(__file__).parent.parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def site(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("site") / "built"
    build(folder)
    return folder


class _Page(HTMLParser):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.links: list[str] = []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, _tag, attrs) -> None:
        for name, value in attrs:
            if name == "id":
                self.ids.append(value)
            elif name in ("href", "src", "srcset"):
                self.links.append(value)


def test_the_results_are_the_readmes(site) -> None:
    page = (site / "index.html").read_text(encoding="utf-8")
    section = README.split("## How Well It Works", 1)[1].split("\n---", 1)[0]
    rows = re.findall(
        r"^\| `([^`]+)`[^|]*\| (\S+) \| (\S+) \| (\S+ s) \| (\S+ s) \|$", section, re.M
    )

    assert len(rows) == 2

    for model, rules, accepted, median, slowest in rows:
        assert (
            f"<th scope=row>{model}</th><td>{rules}</td><td>{median}</td><td>{slowest}</td>" in page
        )
        assert f"<span>{model}</span><b>{accepted}</b>" in page

    people = re.search(r"accepted (\d+%) of the first lines", section)
    assert people is not None
    assert f"first line only</span><b>{people.group(1)}</b>" in page

    # A dot for every commit, and as many filled ones as the percentage says.
    for card in re.findall(r"<b>(\d+)%</b><div class=grain[^>]*>(.*?)</div>", page):
        assert card[1].count("<i") == 50
        assert card[1].count("class=y") * 2 == int(card[0])


def test_every_link_inside_the_site_leads_somewhere(site) -> None:
    pages = {path.name: _Page(path) for path in site.glob("*.html")}

    assert set(pages) == {"index.html", "engineering.html"}

    for name, page in pages.items():
        assert len(page.ids) == len(set(page.ids))

        for link in page.links:
            if link.startswith(("https://", "data:")):
                continue

            file, _, anchor = link.partition("#")
            assert (site / (file or name)).is_file(), link
            assert not anchor or anchor in pages[file or name].ids, link


def test_links_into_the_repository_exist(site) -> None:
    prefix = re.escape(build_site.REPOSITORY)

    for path in site.glob("*.html"):
        for link in re.findall(rf'{prefix}/(?:blob|tree)/main/([^"#]+)', path.read_text("utf-8")):
            assert (ROOT / link).exists(), link


def test_every_wire_of_a_diagram_has_two_ends(site) -> None:
    for path in site.glob("*.html"):
        ends = re.findall(r'data-to="([^"]+)"', path.read_text(encoding="utf-8"))

        assert ends
        assert {end for group in ends for end in group.split()} <= set(_Page(path).ids)


def test_the_python_versions_shown_are_the_ones_ci_runs(site) -> None:
    page = (site / "engineering.html").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    shown = set(re.findall(r"<th scope=\"col\">(3\.\d+)</th>", page))

    assert shown == set(re.findall(r'(?:python: |- )"(3\.\d+)"', workflow))


def test_the_script_finds_every_element_it_uses(site) -> None:
    used = set(re.findall(r'byId\("(\w+)"\)', (site / "site.js").read_text(encoding="utf-8")))

    assert used <= {name for page in site.glob("*.html") for name in _Page(page).ids}


def test_the_history_shows_every_commit_of_its_branches(site) -> None:
    page = (site / "engineering.html").read_text(encoding="utf-8")
    branches = json.loads((ROOT / "site" / "history.json").read_text(encoding="utf-8"))

    assert len(re.findall(r'<circle class="commit c\d"', page)) == sum(
        branch["commits"] for branch in branches
    )

    for branch in branches:
        assert f'/pull/{branch["pull_request"]}"' in page
        assert f">{branch['branch']}</text>" in page


# Refuses every import that the browser would not have, then checks messages as site.js does.
CHECK_IN_A_BARE_PYTHON = """
import importlib.abc, json, pathlib, sys

class OnlyWhatTheSiteLoads(importlib.abc.MetaPathFinder):
    missing = {"google", "httpx", "typer", "click", "rich", "tomlkit"}

    def find_spec(self, name, path=None, target=None):
        if name.partition(".")[0] in self.missing:
            raise ImportError(f"{name} is not loaded by site.js")

site = pathlib.Path(sys.argv[1])
sys.meta_path.insert(0, OnlyWhatTheSiteLoads())
sys.path.insert(0, str(site / "diffsage.zip"))
exec((site / "check.py").read_text(encoding="utf-8"))

import diffsage
assert "diffsage.zip" in diffsage.__file__, diffsage.__file__

use_folder(pathlib.Path(sys.argv[2]))
print(json.dumps([json.loads(check(*pair)) for pair in json.loads(sys.argv[3])]))
"""


def test_the_browser_checker_is_diffsages_own(site, tmp_path) -> None:
    rules = '[commit]\nscopes = ["cart"]\n'
    asked = [
        ["fixed stuff", ""],
        ["feat(login): add a box", rules],
        ["feat(cart): add a box", rules],
        ["Merge branch 'x'", rules],
        ["feat: add a box", "[commit]\ntypes = 3\n"],
        ["feat: add a box", "[commit"],
    ]

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            CHECK_IN_A_BARE_PYTHON,
            str(site),
            str(tmp_path / "repository"),
            json.dumps(asked),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
        check=False,
    )

    assert result.returncode == 0, result.stderr
    answers = json.loads(result.stdout)
    assert [answer["ok"] for answer in answers] == [False, False, True, True, False, False]
    assert [answer["code"] for answer in answers] == [9, 9, 0, 0, 3, 3]
    assert "The first line must look like" in answers[0]["text"]
    assert "'login' is not an allowed scope. Use one of: cart." in answers[1]["text"]
    assert "Invalid TOML syntax" in answers[5]["text"]


def test_a_placeholder_nothing_fills_stops_the_build() -> None:
    assert fill("a {{b}}", {"b": "c"}) == "a c"

    with pytest.raises(SiteError, match="Nothing fills {{typo}}"):
        fill("{{typo}}", {})


def test_the_examples_are_the_smallest_changes(tmp_path, monkeypatch) -> None:
    clone = tmp_path / "clones" / "shop"
    clone.mkdir(parents=True)
    init_git_repo_with_initial_commit(clone)
    commits = []

    # Each commit adds to the file: 9 lines, then 1, then 5.
    for lines in (9, 10, 15):
        (clone / "shop.py").write_text("".join(f"{n}\n" for n in range(lines)))
        run_git(["add", "."], clone)
        run_git(["commit", "-m", f"feat: {lines}"], clone)
        commit = run_git(["rev-parse", "HEAD"], clone).stdout.strip()
        commits.append({"repository": "a/shop", "language": "Python", "commit": commit})

    evaluation = tmp_path / "evaluation"
    evaluation.mkdir()
    (evaluation / "commits.json").write_text(json.dumps(commits))
    monkeypatch.setattr(build_site, "EVALUATION", evaluation)

    chosen = choose_examples(tmp_path / "clones")

    assert [example["lines"] for example in chosen] == [1, 5]
    assert "+9" in chosen[0]["diff"]
    assert "diff --git" not in chosen[0]["diff"]


def test_the_committed_examples_belong_to_the_evaluation() -> None:
    examples = json.loads((ROOT / "site" / "examples.json").read_text(encoding="utf-8"))
    measured = {
        commit["commit"]
        for commit in json.loads((ROOT / "evaluation" / "commits.json").read_text(encoding="utf-8"))
    }

    assert len(examples) == 8
    assert {example["commit"] for example in examples} <= measured
    assert {example["repository"] for example in examples} == set(build_site.LICENSES)
