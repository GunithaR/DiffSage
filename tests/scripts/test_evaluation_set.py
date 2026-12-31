"""scripts/evaluation_set.py: which commits DiffSage is measured on."""

import json

import pytest

from scripts import evaluation_set
from scripts.evaluation_set import EvaluationSetError, Repository, candidates, main, pick
from tests.helpers import init_git_repo_with_initial_commit, run_git

IN_2026 = "2026-06-01T12:00:00Z"


@pytest.fixture
def clone(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_AUTHOR_DATE", IN_2026)
    monkeypatch.setenv("GIT_COMMITTER_DATE", IN_2026)
    folder = tmp_path / "clones" / "shop"
    folder.mkdir(parents=True)
    init_git_repo_with_initial_commit(folder)
    return folder


def commit(clone, message: str, lines: int = 5, name: str = "shop.py", author: str = "") -> str:
    path = clone / name
    before = path.read_text() if path.exists() else ""
    path.write_text(before + "x\n" * lines)
    run_git(["add", name], clone)
    options = ["--author", author] if author else []
    run_git(["commit", "-m", message, *options], clone)
    return run_git(["rev-parse", "HEAD"], clone).stdout.strip()


def subjects(clone) -> list[str]:
    return [c.human_subject for c in candidates(clone, Repository("a/shop", "Python", 1))]


def test_a_persons_conventional_commit_is_a_candidate(clone) -> None:
    done = commit(clone, "fix(cart): round totals (#12)\n\nWhy.", lines=7)

    [found] = candidates(clone, Repository("a/shop", "Python", 1))

    assert found.commit == done
    assert found.human_subject == "fix(cart): round totals"
    assert (found.repository, found.language) == ("a/shop", "Python")
    assert (found.files, found.lines) == (1, 7)


@pytest.mark.parametrize(
    "message",
    [
        "updated stuff",
        'Revert "feat: x"',
        "chore(deps): update pytest",
        "chore(release): prepare 1.2",
        "chore: bump version",
        "chore: v1.2.0",
        "feat: x\n\nCo-authored-by: Claude <noreply@anthropic.com>",
        "feat: x\n\nCo-Authored-By: Copilot <copilot@github.com>",
        "feat: x\n\nGenerated with an assistant",
        "feat: x\n\nAssisted By: AI",
        "feat: x\n\nCo-authored-by: some-agent[bot] <1+some-agent[bot]@example.com>",
        "feat: x\n\nCo-authored-by: TRAE AI Assistant <trae@example.com>",
        "feat: x\n\nScope-risk: narrow",
    ],
)
def test_messages_that_say_nothing_about_people_are_left_out(clone, message) -> None:
    commit(clone, message)

    assert subjects(clone) == []


def test_a_human_co_author_is_fine(clone) -> None:
    commit(clone, "feat: x\n\nCo-authored-by: Sam <sam@example.com>")

    assert subjects(clone) == ["feat: x"]


@pytest.mark.parametrize(
    "author",
    ["renovate[bot] <bot@example.com>", "Charm <1+charmcli@users.noreply.github.com>"],
)
def test_bots_are_left_out(clone, author) -> None:
    commit(clone, "fix: x", author=author)

    assert subjects(clone) == []


def test_very_small_and_very_large_changes_are_left_out(clone) -> None:
    commit(clone, "fix: tiny", lines=2)
    commit(clone, "fix: huge", lines=401)
    commit(clone, "fix: smallest", lines=3)
    commit(clone, "fix: largest", lines=400)

    assert sorted(subjects(clone)) == ["fix: largest", "fix: smallest"]


def test_lockfiles_do_not_count(clone) -> None:
    commit(clone, "fix: only the lockfile", lines=50, name="uv.lock")

    assert subjects(clone) == []


def test_other_years_merges_and_the_first_commit_are_left_out(clone, monkeypatch) -> None:
    run_git(["switch", "-c", "side"], clone)
    commit(clone, "feat: on a branch", name="side.py")
    run_git(["switch", "main"], clone)
    commit(clone, "feat: on main")
    run_git(["merge", "--no-ff", "-m", "feat: merged", "side"], clone)
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2025-06-01T12:00:00Z")
    commit(clone, "feat: too old")

    assert sorted(subjects(clone)) == ["feat: on a branch", "feat: on main"]


def test_the_choice_is_the_same_every_time(clone) -> None:
    for number in range(8):
        commit(clone, f"feat: change {number}")
    repository = Repository("a/shop", "Python", 3)

    first = pick(clone, repository)

    assert len(first) == 3
    assert pick(clone, repository) == first


def test_too_few_commits_is_an_error(clone) -> None:
    with pytest.raises(EvaluationSetError, match="0 usable commits; 3 are needed"):
        pick(clone, Repository("a/shop", "Python", 3))


def test_the_set_is_written_as_json(clone, tmp_path, monkeypatch) -> None:
    commit(clone, "feat: añadir")
    monkeypatch.setattr(evaluation_set, "REPOSITORIES", (Repository("a/shop", "Python", 1),))
    output = tmp_path / "commits.json"

    assert main([str(clone.parent)], output) == 0

    [entry] = json.loads(output.read_text(encoding="utf-8"))
    assert entry["human_subject"] == "feat: añadir"


def test_a_missing_clone_says_what_to_do(tmp_path, capsys) -> None:
    output = tmp_path / "commits.json"

    assert main([str(tmp_path)], output) == 1
    assert "evaluation/README.md" in capsys.readouterr().err
    assert not output.exists()


def test_the_real_set_has_fifty_commits() -> None:
    assert sum(repository.count for repository in evaluation_set.REPOSITORIES) == 50
