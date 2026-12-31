"""Judge the messages of the evaluation, without being told who wrote them.

    python scripts/evaluation_review.py <folder with the clones>

For each commit: its change, then the first line of every message (each model's, and the
person's) in shuffled order. A model's message whose first line was accepted is then
judged as a whole. Answers are saved after every commit, so stop whenever you like.

The scores are shown only when every commit is done: seeing them earlier would tell the
reviewer which way they lean. `--again` judges some commits a second time, days later,
to see how far one reviewer agrees with themselves.
"""

import argparse
import hashlib
import json
import random
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EVALUATION = ROOT / "evaluation"
HUMAN = "human"
AGAIN = 10

YES = "yes"
ANSWERS = {
    "y": YES,
    "w": "wrong",
    "v": "vague",
    "m": "misses the main point",
    "t": "wrong type",
    "b": "badly worded",
}
KEYS = (
    "y = yes, as it is   w = says something wrong   v = vague   m = misses the main point\n"
    "t = wrong type      b = badly worded           d = show the change again\n"
    "r = restart this commit                        q = stop (this commit is not saved)"
)


class ReviewError(Exception):
    """The review cannot start; the message says why."""


class Stop(Exception):
    """The reviewer wants to stop."""


class Restart(Exception):
    """The reviewer wants to judge this commit from the start."""


@dataclass(frozen=True, slots=True)
class Message:
    source: str
    text: str

    @property
    def subject(self) -> str:
        return self.text.splitlines()[0]

    @property
    def has_body(self) -> bool:
        return len(self.text.splitlines()) > 1


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_messages(evaluation: Path) -> tuple[list[dict[str, Any]], dict[str, list[Message]]]:
    """The commits in the order to judge them, and every message written for each."""

    commits = _read(evaluation / "commits.json")
    messages = {c["commit"]: [Message(HUMAN, c["human_subject"])] for c in commits}
    files = sorted((evaluation / "results").glob("*.json"))

    if not files:
        raise ReviewError("There are no results yet. Run scripts/evaluation_run.py first.")

    for path in files:
        results = {entry["commit"]: entry["message"] for entry in _read(path)["results"]}

        if missing := messages.keys() - results.keys():
            raise ReviewError(f"{path.name} still lacks {len(missing)} commits. Finish it first.")

        for commit, found in messages.items():
            # A reply that could not be used is not shown: it counts as not accepted.
            if results[commit] is not None:
                found.append(Message(path.stem, results[commit]))

    # Mixed, so that a review that stops early still covers every repository.
    commits.sort(key=lambda c: hashlib.sha256(f"review {c['commit']}".encode()).hexdigest())
    return commits, messages


def show_change(clone: Path, commit: str) -> None:
    """The change, without its message. Git pages it when it does not fit the screen."""

    subprocess.run(
        ["git", "show", "--format=", "--stat", "--patch", "--no-ext-diff", "--no-textconv", commit],
        cwd=clone,
        check=True,
    )


def _ask(question: str, clone: Path, commit: str) -> str:
    while True:
        key = input(question).strip().lower()

        if key == "q":
            raise Stop
        if key == "r":
            raise Restart
        if key == "d":
            show_change(clone, commit)
        elif key in ANSWERS:
            return ANSWERS[key]
        else:
            print(KEYS)


def judge(clone: Path, commit: str, messages: list[Message], seed: str) -> list[dict[str, Any]]:
    """One judgement per message, asked with no hint of who wrote it."""

    # The same first line is one question, so that it cannot get two answers.
    subjects = list(dict.fromkeys(message.subject for message in messages))
    random.Random(f"{seed} {commit}").shuffle(subjects)
    print("\nFirst lines:\n")

    for number, subject in enumerate(subjects, 1):
        print(f"  {number}. {subject}")

    print("\nWould you commit it as it is?")
    first = {
        subject: _ask(f"  {number}? ", clone, commit) for number, subject in enumerate(subjects, 1)
    }
    judgements = []

    for message in sorted(messages, key=lambda m: subjects.index(m.subject)):
        whole = None

        if message.source != HUMAN:
            whole = first[message.subject]

            if whole == YES and message.has_body:
                print(f"\n{message.text}\n")
                whole = _ask("The whole message, as it is? ", clone, commit)

        judgements.append(
            {
                "commit": commit,
                "source": message.source,
                "message": message.text,
                "first_line": first[message.subject],
                "whole": whole,
            }
        )

    return judgements


def review(clones: Path, evaluation: Path, *, again: bool) -> None:
    """Judge the commits that are left."""

    commits, messages = load_messages(evaluation)
    path = evaluation / ("reviews-again.json" if again else "reviews.json")
    commits = commits[:AGAIN] if again else commits
    judgements = _read(path) if path.exists() else []
    done = {judgement["commit"] for judgement in judgements}
    left = [commit for commit in commits if commit["commit"] not in done]

    if left:
        print(f"{KEYS}\n")

    while left:
        commit = left[0]
        clone = clones / commit["repository"].split("/")[1]
        title = f"Commit {len(commits) - len(left) + 1} of {len(commits)}, {commit['repository']}"

        try:
            input(f"\n=== {title}. Enter shows the change (q closes a long one). ")
            show_change(clone, commit["commit"])
            answers = judge(clone, commit["commit"], messages[commit["commit"]], path.stem)

            if input("\nEnter = save, r = restart this commit: ").strip().lower() == "r":
                raise Restart
        except Restart:
            continue

        judgements += answers
        path.write_text(
            json.dumps(judgements, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        left.pop(0)


def _finished(evaluation: Path) -> bool:
    path = evaluation / "reviews.json"
    commits = {commit["commit"] for commit in _read(evaluation / "commits.json")}
    return path.exists() and commits <= {judgement["commit"] for judgement in _read(path)}


def scores(evaluation: Path) -> str:
    """The Markdown table for a finished review, and why messages were refused."""

    judgements = _read(evaluation / "reviews.json")
    total = len({judgement["commit"] for judgement in judgements})
    sources = sorted({j["source"] for j in judgements}, key=lambda s: (s == HUMAN, s))
    rows = ["| Written by | First line accepted | Whole message accepted |", "|---|---|---|"]
    reasons = []

    for source in sources:
        own = [j for j in judgements if j["source"] == source]
        first = sum(j["first_line"] == YES for j in own)
        whole = sum(j["whole"] == YES for j in own)
        # Of all commits: one that got no usable message is one that was not accepted.
        whole_text = "not judged" if source == HUMAN else f"{whole / total:.0%}"
        rows.append(f"| {source} | {first / total:.0%} | {whole_text} |")
        refused = Counter(
            reason
            for j in own
            if (reason := j["first_line"] if source == HUMAN else j["whole"]) != YES
        )
        reasons.append(
            f"{source} refused for: "
            + (", ".join(f"{why} {count}" for why, count in refused.most_common()) or "nothing")
        )

    return "\n".join([*rows, "", f"{total} commits.", *reasons])


def agreement(evaluation: Path) -> str:
    """How often the second judgement was the same as the first, yes or no."""

    before = {(j["commit"], j["source"]): j for j in _read(evaluation / "reviews.json")}
    pairs = [
        (before[j["commit"], j["source"]]["first_line"] == YES, j["first_line"] == YES)
        for j in _read(evaluation / "reviews-again.json")
    ]
    same = sum(first == second for first, second in pairs)
    return f"Judged twice: the same answer for {same} of {len(pairs)} first lines."


def main(argv: list[str] | None = None, evaluation: Path = EVALUATION) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("clones", type=Path, help="The folder that holds the clones.")
    parser.add_argument(
        "--again", action="store_true", help=f"Judge {AGAIN} commits a second time, days later."
    )
    given = parser.parse_args(argv)
    clones = given.clones.resolve()

    try:
        if given.again and not _finished(evaluation):
            raise ReviewError("Finish the first review before judging again.")

        review(clones, evaluation, again=given.again)
    except ReviewError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except (Stop, KeyboardInterrupt, EOFError):
        print("\nStopped. Finished commits are saved; the same command continues.")
        return 0

    print("\n" + (agreement(evaluation) if given.again else scores(evaluation)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
