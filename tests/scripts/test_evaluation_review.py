"""scripts/evaluation_review.py: judging messages without knowing who wrote them."""

import json

import pytest

from scripts import evaluation_review
from scripts.evaluation_review import main, show_change
from tests.helpers import init_git_repo_with_initial_commit, run_git

HUMAN = {"one": "fix: by a person 1", "two": "fix: by a person 2"}
MODEL = {"one": "fix: by a model 1\n\n- Body one.", "two": "fix: by a model 2"}


@pytest.fixture
def evaluation(tmp_path):
    folder = tmp_path / "evaluation"
    (folder / "results").mkdir(parents=True)
    write(
        folder / "commits.json",
        [{"repository": "a/shop", "commit": c, "human_subject": s} for c, s in HUMAN.items()],
    )
    save_results(folder, MODEL)
    return folder


def write(path, content) -> None:
    path.write_text(json.dumps(content), encoding="utf-8")


def save_results(folder, messages) -> None:
    entries = [{"commit": c, "message": m} for c, m in messages.items()]
    write(folder / "results" / "model.json", {"results": entries})


@pytest.fixture
def person(monkeypatch, capsys):
    """A reviewer who answers by what is asked, with the change shown by a stand-in."""

    monkeypatch.setattr(evaluation_review, "show_change", lambda _clone, c: print(f"<{c}>"))

    class Person:
        def __init__(self) -> None:
            # Text of a first line, or "whole" for the second question -> the key to press.
            self.answers: dict[str, list[str]] = {}
            self.screen = ""

        def __call__(self, question: str) -> str:
            new = capsys.readouterr().out
            self.screen += new + question

            if question.strip().rstrip("?").isdigit():
                number = question.strip().rstrip("?")
                shown = self.screen.rsplit("First lines:", 1)[1]
                line = next(
                    x for x in shown.splitlines() if x.strip().startswith(f"{number}. ")
                ).split(". ", 1)[1]
                return self._answer(line)

            return self._answer("whole") if question.startswith("The whole") else ""

        def _answer(self, about: str) -> str:
            planned = self.answers.get(about, [])
            return planned.pop(0) if planned else "y"

    reviewer = Person()
    monkeypatch.setattr("builtins.input", reviewer)
    return reviewer


def judged(evaluation, name: str = "reviews.json") -> dict:
    path = evaluation / name
    entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    return {(e["commit"], e["source"]): (e["first_line"], e["whole"]) for e in entries}


def test_every_message_is_judged_and_scored(evaluation, tmp_path, person, capsys) -> None:
    person.answers = {"fix: by a person 1": ["v"], "whole": ["w"]}

    assert main([str(tmp_path)], evaluation) == 0

    assert judged(evaluation) == {
        ("one", "human"): ("vague", None),
        ("one", "model"): ("yes", "wrong"),
        ("two", "human"): ("yes", None),
        ("two", "model"): ("yes", "yes"),
    }
    out = capsys.readouterr().out
    assert "| model | 100% | 50% |" in out
    assert "| human | 50% | not judged |" in out
    assert "model refused for: wrong 1" in out


def test_the_reviewer_is_never_told_who_wrote_a_message(evaluation, tmp_path, person) -> None:
    save_results(evaluation, {"one": "fix: alpha\n\n- Body.", "two": "fix: beta"})

    main([str(tmp_path)], evaluation)

    assert "model" not in person.screen
    assert "human" not in person.screen


def test_the_order_does_not_give_the_author_away(evaluation, tmp_path, person) -> None:
    commits = [f"c{number}" for number in range(30)]
    write(
        evaluation / "commits.json",
        [{"repository": "a/shop", "commit": c, "human_subject": f"fix: H {c}"} for c in commits],
    )
    save_results(evaluation, {c: f"fix: M {c}" for c in commits})

    main([str(tmp_path)], evaluation)

    human_first = sum(f"1. fix: H {c}\n" in person.screen for c in commits)
    assert 5 < human_first < 25


def test_a_refused_first_line_is_not_asked_about_again(evaluation, tmp_path, person) -> None:
    person.answers = {"fix: by a model 1": ["m"]}

    main([str(tmp_path)], evaluation)

    assert judged(evaluation)["one", "model"] == ("misses the main point", "misses the main point")
    assert "The whole message" not in person.screen


def test_the_same_first_line_gets_one_question(evaluation, tmp_path, person) -> None:
    save_results(evaluation, {**HUMAN, "two": "fix: other"})
    person.answers = {"fix: by a person 1": ["t"]}

    main([str(tmp_path)], evaluation)

    assert judged(evaluation)["one", "human"][0] == "wrong type"
    assert judged(evaluation)["one", "model"][0] == "wrong type"


def test_stopping_keeps_finished_commits_and_shows_no_scores(
    evaluation, tmp_path, person, capsys
) -> None:
    order = [c["commit"] for c in evaluation_review.load_messages(evaluation)[0]]
    person.answers = {HUMAN[order[1]]: ["q"]}

    assert main([str(tmp_path)], evaluation) == 0

    assert {commit for commit, _source in judged(evaluation)} == {order[0]}
    out = capsys.readouterr().out
    assert "Stopped." in out
    assert "accepted" not in out

    main([str(tmp_path)], evaluation)
    assert len(judged(evaluation)) == 4
    assert person.screen.count(f"<{order[0]}>") == 1


def test_restarting_a_commit_and_other_keys(evaluation, tmp_path, person) -> None:
    person.answers = {"fix: by a person 1": ["w", "x", "d", "y"], "fix: by a model 1": ["r", "y"]}

    main([str(tmp_path)], evaluation)

    # Whichever came first, no answer from before the restart is kept twice.
    entries = json.loads((evaluation / "reviews.json").read_text(encoding="utf-8"))
    assert len(entries) == 4
    assert person.screen.count("<one>") >= 2


def test_an_unusable_reply_counts_as_not_accepted(evaluation, tmp_path, person, capsys) -> None:
    save_results(evaluation, {"one": None, "two": "fix: fine"})

    main([str(tmp_path)], evaluation)

    assert person.screen.count("fix: fine") >= 1
    assert "| model | 50% | 50% |" in capsys.readouterr().out


@pytest.mark.usefixtures("person")
def test_judging_again_reports_how_often_the_answer_was_the_same(
    evaluation, tmp_path, person, capsys
) -> None:
    assert main([str(tmp_path), "--again"], evaluation) == 1
    assert "Finish the first review" in capsys.readouterr().err

    main([str(tmp_path)], evaluation)
    person.answers = {"fix: by a person 1": ["v"]}

    assert main([str(tmp_path), "--again"], evaluation) == 0
    assert "the same answer for 3 of 4 first lines" in capsys.readouterr().out
    assert judged(evaluation)["one", "human"] == ("yes", None)


def test_unfinished_results_are_refused(evaluation, tmp_path, capsys) -> None:
    save_results(evaluation, {"one": "fix: x"})

    assert main([str(tmp_path)], evaluation) == 1
    assert "model.json still lacks 1 commits" in capsys.readouterr().err


def test_the_change_is_shown_without_its_message(tmp_path, capfd) -> None:
    init_git_repo_with_initial_commit(tmp_path)
    (tmp_path / "shop.py").write_text("price = 1\n")
    run_git(["add", "."], tmp_path)
    run_git(["commit", "-m", "feat: the secret author"], tmp_path)

    show_change(tmp_path, "HEAD")

    shown = capfd.readouterr().out
    assert "+price = 1" in shown
    assert "secret author" not in shown
    assert "Test User" not in shown
