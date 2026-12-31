"""Have DiffSage write a message for each commit in evaluation/commits.json.

    python scripts/evaluation_run.py <folder with the clones> --provider gemini \\
        --model gemini-3.5-flash-lite

Each run does up to --limit commits and saves after every one, so it can be stopped with
Ctrl+C and continued later with the same command. The results of one model are in
evaluation/results/<model>.json.

It runs the real `diffsage commit --dry-run --json`, as a person would, with DiffSage's
default settings whatever this computer is set up with.
"""

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from diffsage.config.defaults import DEFAULT_CONFIG, PROVIDER_DEFAULTS
from diffsage.exceptions import CommitMessageCheckError
from diffsage.parsers.commit_message_parser import check_commit_message

ROOT = Path(__file__).resolve().parent.parent
COMMITS = ROOT / "evaluation" / "commits.json"
RESULTS = ROOT / "evaluation" / "results"

# The AI answered, but with nothing usable: DiffSage failed at this commit, and that is a
# result. Any other failure (no connection, a rate limit, no key) says nothing about the
# messages, so it stops the run and the commit is tried again next time.
_NO_USABLE_REPLY = ("cut off", "blocked", "stopped the reply", "empty reply", "no reply")


class EvaluationRunError(Exception):
    """The run cannot go on; the message says why."""


def _git(arguments: list[str], cwd: Path) -> str:
    try:
        return subprocess.run(
            ["git", *arguments],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", None) or error
        raise EvaluationRunError(f"git {arguments[0]} failed in {cwd}: {detail}") from error


def stage_commit(clone: Path, commit: str, folder: Path) -> None:
    """Make `folder` a repository in which exactly the changes of `commit` are staged,
    on top of the history its author had.

    It borrows the clone's objects and writes none of the project's files, so nothing of
    the project can run and its own configuration is not read.
    """

    objects = Path(_git(["rev-parse", "--path-format=absolute", "--git-path", "objects"], clone))
    _git(["init", "--quiet", "--initial-branch=main"], folder)
    # "\n" on every system: with "\r\n", Git takes the "\r" as part of the path.
    (folder / ".git" / "objects" / "info" / "alternates").write_text(
        f"{objects.as_posix()}\n", encoding="utf-8", newline="\n"
    )

    if (objects.parent / "shallow").exists():
        shutil.copy(objects.parent / "shallow", folder / ".git" / "shallow")

    _git(["update-ref", "refs/heads/main", f"{commit}^"], folder)
    _git(["read-tree", commit], folder)


def environment(provider: str) -> dict[str, str]:
    """This computer's environment, with DiffSage's default settings pinned over its own
    configuration. Keys are still found where they are stored."""

    own = PROVIDER_DEFAULTS.get(provider)
    ai, network = DEFAULT_CONFIG.ai, DEFAULT_CONFIG.network
    settings = {
        "MAX_OUTPUT_TOKENS": (own and own.ai and own.ai.max_output_tokens) or ai.max_output_tokens,
        "MAX_DIFF_CHARACTERS": (own and own.ai and own.ai.max_diff_characters)
        or ai.max_diff_characters,
        "TIMEOUT": (own and own.network and own.network.timeout) or network.timeout,
        "MAX_RETRIES": network.max_retries,
    }

    return {
        **os.environ,
        **{f"DIFFSAGE_{name}": str(value) for name, value in settings.items()},
        # A person's Git settings can change how a diff looks.
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }


def _follows_rules(message: str) -> bool:
    try:
        check_commit_message(message)
    except CommitMessageCheckError:
        return False

    return True


def draft(clone: Path, commit: str, provider: str, options: list[str]) -> dict[str, Any]:
    """DiffSage's message for one commit, and how long the whole command took."""

    with tempfile.TemporaryDirectory() as folder:
        stage_commit(clone, commit, Path(folder))
        started = time.perf_counter()
        result = subprocess.run(
            [sys.executable, "-m", "diffsage", "commit", "--dry-run", "--json", *options],
            cwd=folder,
            env=environment(provider),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        seconds = round(time.perf_counter() - started, 1)

    try:
        reply = json.loads(result.stdout)
    except ValueError as error:
        raise EvaluationRunError(f"DiffSage failed: {result.stderr.strip()[-500:]}") from error

    entry: dict[str, Any] = {"commit": commit, "seconds": seconds}

    if reply["ok"]:
        message = reply["message"]["text"]
        return entry | {
            "message": message,
            "follows_rules": _follows_rules(message),
            "notices": reply["notices"],
        }

    problem = reply["error"]["message"]

    if reply["error"]["kind"] != "ai_output" and not any(
        sign in problem for sign in _NO_USABLE_REPLY
    ):
        raise EvaluationRunError(problem)

    return entry | {"message": None, "follows_rules": False, "error": problem}


def _code_version() -> str:
    """Identifies the DiffSage code that writes the messages."""

    if _git(["status", "--porcelain", "--", "src"], ROOT):
        raise EvaluationRunError(
            "src/ has uncommitted changes. Commit them first, so that the results belong to "
            "a known version."
        )

    return _git(["rev-parse", "HEAD:src"], ROOT)


def load_results(path: Path, provider: str, model: str, code: str) -> dict[str, Any]:
    if not path.exists():
        return {"provider": provider, "model": model, "code": code, "started": "", "results": []}

    saved: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))

    if saved["code"] != code:
        raise EvaluationRunError(
            f"{path.name} was made by another version of DiffSage, and one table must not mix "
            "two. To measure this version, move that file away and start again."
        )

    return saved


def summary(saved: dict[str, Any], total: int) -> str:
    results = saved["results"]

    if not results:
        return f"{saved['model']}: 0 of {total} commits done."

    good = sum(entry["follows_rules"] for entry in results)
    seconds = [entry["seconds"] for entry in results]
    return (
        f"{saved['model']}: {len(results)} of {total} commits done. "
        f"{good} of {len(results)} messages follow the rules "
        f"({good / len(results):.0%}). Median {statistics.median(seconds):.1f} s, "
        f"slowest {max(seconds):.1f} s."
    )


def run(
    clones: Path, provider: str, model: str, base_url: str | None, limit: int, output: Path
) -> None:
    commits = json.loads(COMMITS.read_text(encoding="utf-8"))
    path = output / f"{re.sub(r'[^A-Za-z0-9.]+', '-', model)}.json"
    saved = load_results(path, provider, model, _code_version())
    saved["started"] = saved["started"] or datetime.now(UTC).date().isoformat()
    done = {entry["commit"] for entry in saved["results"]}
    options = ["--provider", provider, "--model", model]
    options += ["--base-url", base_url] if base_url else []

    try:
        for commit in [c for c in commits if c["commit"] not in done][:limit]:
            clone = clones / commit["repository"].split("/")[1]
            entry = draft(clone, commit["commit"], provider, options)
            saved["results"].append(entry)
            output.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(saved, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            first = (entry["message"] or f"FAILED: {entry['error']}").splitlines()[0]
            print(f"{len(saved['results']):2} {entry['seconds']:5.1f} s  {first}", flush=True)
    finally:
        print(summary(saved, len(commits)))


def main(argv: list[str] | None = None, output: Path = RESULTS) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("clones", type=Path, help="The folder that holds the clones.")
    parser.add_argument("--provider", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url")
    parser.add_argument("--limit", type=int, default=10, help="Commits in this run (default 10).")
    given = parser.parse_args(argv)

    try:
        run(
            given.clones.resolve(),
            given.provider,
            given.model,
            given.base_url,
            given.limit,
            output,
        )
    except EvaluationRunError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped. The same command continues from here.", file=sys.stderr)
        return 130

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
