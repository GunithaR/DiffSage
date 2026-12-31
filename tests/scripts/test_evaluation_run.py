"""scripts/evaluation_run.py: DiffSage's messages for the evaluation set."""

import json
import subprocess

import pytest

from diffsage.exceptions import (
    ContentBlockedError,
    EmptyResponseError,
    ResponseTruncatedError,
)
from scripts import evaluation_run
from scripts.evaluation_run import EvaluationRunError, draft, environment, main, stage_commit
from tests.helpers import init_git_repo_with_initial_commit, run_git

REAL_RUN = subprocess.run
OPTIONS = ["--provider", "gemini", "--model", "some/model:1"]


@pytest.fixture
def clone(tmp_path):
    """A project with its own DiffSage rules and two commits to measure."""

    folder = tmp_path / "clones" / "shop"
    folder.mkdir(parents=True)
    init_git_repo_with_initial_commit(folder)
    (folder / ".diffsage.toml").write_text('[commit]\ntypes = ["only-this"]\n')
    (folder / "shop.py").write_text("first\n")
    run_git(["add", "."], folder)
    run_git(["commit", "-m", "feat: first"], folder)
    (folder / "shop.py").write_text("first\nsecond\n")
    run_git(["commit", "-am", "feat: second"], folder)
    return folder


@pytest.fixture
def commits(clone, tmp_path, monkeypatch) -> list[str]:
    hashes = run_git(["rev-list", "-2", "HEAD"], clone).stdout.split()
    path = tmp_path / "commits.json"
    path.write_text(json.dumps([{"repository": "a/shop", "commit": h} for h in hashes]))
    monkeypatch.setattr(evaluation_run, "COMMITS", path)
    monkeypatch.setattr(evaluation_run, "_code_version", lambda: "v1")
    return hashes


@pytest.fixture
def replies(monkeypatch) -> list:
    """What `diffsage commit` answers, in order; every other command really runs."""

    queue: list = []

    def fake_run(command, **options):
        if "diffsage" not in command:
            return REAL_RUN(command, **options)

        reply = queue.pop(0)

        if isinstance(reply, BaseException):
            raise reply

        return subprocess.CompletedProcess(command, 0, stdout=json.dumps(reply), stderr="")

    monkeypatch.setattr(evaluation_run.subprocess, "run", fake_run)
    return queue


def message(text: str) -> dict:
    return {"ok": True, "message": {"text": text}, "notices": []}


def failure(kind: str, text: str) -> dict:
    return {"ok": False, "error": {"kind": kind, "message": text}}


def run_main(clone, tmp_path, *more: str) -> int:
    return main([str(clone.parent), *OPTIONS, *more], tmp_path / "results")


def saved(tmp_path) -> dict:
    return json.loads((tmp_path / "results" / "some-model-1.json").read_text(encoding="utf-8"))


def test_exactly_the_commits_changes_are_staged(clone, tmp_path) -> None:
    folder = tmp_path / "staged"
    folder.mkdir()
    head = run_git(["rev-parse", "HEAD"], clone).stdout.strip()

    stage_commit(clone, head, folder)

    diff = run_git(["diff", "--staged"], folder).stdout
    assert "+second" in diff
    assert "+first" not in diff
    # The history before it, which `diffsage commit` also reads, and not its own message.
    assert run_git(["log", "-1", "--format=%s"], folder).stdout.strip() == "feat: first"
    # None of the project's files, so none of its configuration.
    assert [path.name for path in folder.iterdir()] == [".git"]


def test_a_shallow_clone_works(clone, tmp_path) -> None:
    shallow = tmp_path / "shallow"
    run_git(["clone", "--quiet", "--depth=2", clone.as_uri(), str(shallow)], tmp_path)
    folder = tmp_path / "staged"
    folder.mkdir()

    stage_commit(shallow, run_git(["rev-parse", "HEAD"], shallow).stdout.strip(), folder)

    assert run_git(["rev-list", "--count", "HEAD"], folder).stdout.strip() == "1"


def test_this_computers_settings_are_replaced_by_the_defaults(monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_TIMEOUT", "7")

    assert environment("gemini")["DIFFSAGE_TIMEOUT"] == "30"
    assert environment("openai-compatible")["DIFFSAGE_TIMEOUT"] == "180"
    assert environment("openai-compatible")["DIFFSAGE_MAX_DIFF_CHARACTERS"] == "30000"


def test_the_real_command_reads_the_staged_commit(clone, tmp_path, monkeypatch) -> None:
    """No AI: with nothing running at the address, DiffSage gets as far as asking it."""

    for variable in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(variable, str(tmp_path / "home"))
    monkeypatch.setitem(evaluation_run.environment.__globals__, "DEFAULT_CONFIG", _no_retries())
    head = run_git(["rev-parse", "HEAD"], clone).stdout.strip()
    options = ["--provider", "openai-compatible", "--model", "m"]

    with pytest.raises(EvaluationRunError, match="Nothing is running at"):
        draft(clone, head, "openai-compatible", [*options, "--base-url", "http://127.0.0.1:9/v1"])


def _no_retries():
    config = evaluation_run.DEFAULT_CONFIG
    return config.model_copy(
        update={"network": config.network.model_copy(update={"max_retries": 0})}
    )


def test_results_are_saved_and_summarised(clone, commits, replies, tmp_path, capsys) -> None:
    replies += [message("feat: añadir"), message("Added something")]

    assert run_main(clone, tmp_path) == 0

    results = saved(tmp_path)["results"]
    assert [entry["commit"] for entry in results] == commits
    assert [entry["follows_rules"] for entry in results] == [True, False]
    assert results[0]["message"] == "feat: añadir"
    assert "2 of 2 commits done. 1 of 2 messages follow the rules (50%)" in capsys.readouterr().out


@pytest.mark.usefixtures("commits")
def test_a_run_continues_where_the_last_one_stopped(clone, replies, tmp_path) -> None:
    replies += [message("feat: one"), KeyboardInterrupt()]
    assert run_main(clone, tmp_path) == 130

    replies.append(message("feat: two"))
    assert run_main(clone, tmp_path) == 0

    assert [entry["message"] for entry in saved(tmp_path)["results"]] == ["feat: one", "feat: two"]


@pytest.mark.usefixtures("commits")
def test_the_limit_ends_a_run_early(clone, replies, tmp_path) -> None:
    replies.append(message("feat: one"))

    assert run_main(clone, tmp_path, "--limit", "1") == 0
    assert len(saved(tmp_path)["results"]) == 1


@pytest.mark.usefixtures("commits")
@pytest.mark.parametrize(
    ("kind", "text"),
    [
        ("ai_output", "Commit message is empty."),
        ("ai_provider", ResponseTruncatedError().message),
        ("ai_provider", EmptyResponseError().message),
        ("ai_provider", ContentBlockedError("The AI server blocked the prompt.").message),
    ],
)
def test_a_useless_reply_counts_as_a_failure(clone, replies, tmp_path, kind, text) -> None:
    replies += [failure(kind, text), message("feat: two")]

    assert run_main(clone, tmp_path) == 0

    first = saved(tmp_path)["results"][0]
    assert (first["message"], first["follows_rules"], first["error"]) == (None, False, text)


@pytest.mark.usefixtures("commits")
@pytest.mark.parametrize("kind", ["ai_provider", "credentials"])
def test_an_outage_stops_the_run_and_is_not_a_result(
    clone, replies, tmp_path, capsys, kind
) -> None:
    replies += [message("feat: one"), failure(kind, "Gemini could not be reached.")]

    assert run_main(clone, tmp_path) == 1

    assert len(saved(tmp_path)["results"]) == 1
    assert "Stopped: Gemini could not be reached." in capsys.readouterr().err


@pytest.mark.usefixtures("commits")
def test_two_versions_of_diffsage_are_not_mixed(
    clone, replies, tmp_path, capsys, monkeypatch
) -> None:
    replies.append(message("feat: one"))
    run_main(clone, tmp_path, "--limit", "1")
    monkeypatch.setattr(evaluation_run, "_code_version", lambda: "v2")

    assert run_main(clone, tmp_path) == 1
    assert "another version of DiffSage" in capsys.readouterr().err
