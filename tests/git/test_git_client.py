import subprocess
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from diffsage.exceptions import CommitFailedError
from diffsage.git.client import GitClient
from diffsage.models.git import GitCommit
from tests.helpers import (
    init_git_repo,
    init_git_repo_with_initial_commit,
    install_failing_pre_commit_hook,
    run_git,
)


def test_is_git_repository_returns_false_for_non_git_directory(tmp_path: Path) -> None:
    client = GitClient(tmp_path)

    assert client.is_git_repository() is False


def test_is_git_repository_returns_true_for_git_repository(tmp_path: Path) -> None:
    init_git_repo(tmp_path)
    client = GitClient(tmp_path)

    assert client.is_git_repository() is True


def test_repository_root_returns_repository_root(tmp_path: Path) -> None:
    init_git_repo(tmp_path)
    client = GitClient(tmp_path)

    assert client.repository_root() == tmp_path


def test_current_branch_returns_current_branch(tmp_path: Path) -> None:
    init_git_repo(tmp_path)
    client = GitClient(tmp_path)

    assert client.current_branch() == "main"


def test_current_commit_returns_current_commit_hash(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    expected = run_git(
        ["rev-parse", "HEAD"],
        tmp_path,
    ).stdout.strip()

    client = GitClient(tmp_path)

    assert client.current_commit() == expected


def test_staged_diff_returns_git_diff(tmp_path: Path) -> None:
    init_git_repo(tmp_path)

    readme = tmp_path / "README.md"
    readme.write_text("# DiffSage\n")

    run_git(["add", "README.md"], tmp_path)

    client = GitClient(tmp_path)
    diff = client.staged_diff()

    assert "diff --git" in diff
    assert "README.md" in diff
    assert "+# DiffSage" in diff


def test_recent_commits_return_commit_history(tmp_path: Path) -> None:
    init_git_repo(tmp_path)

    readme = tmp_path / "README.md"
    readme.write_text("# DiffSage\n")

    run_git(["add", "README.md"], tmp_path)
    run_git(["commit", "-m", "docs: add README"], tmp_path)

    readme.write_text("# DiffSage\n\nUpdated\n")

    run_git(["add", "README.md"], tmp_path)
    run_git(["commit", "-m", "feat: update README"], tmp_path)

    client = GitClient(tmp_path)
    commits = client.recent_commits(limit=2)

    assert len(commits) == 2

    assert commits[0].message == "feat: update README"
    assert commits[1].message == "docs: add README"

    assert all(isinstance(commit, GitCommit) for commit in commits)

    assert commits[0].author == "Test User"
    assert isinstance(commits[0].date, datetime)
    assert len(commits[0].hash) >= 40


def test_branches_return_local_branches(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    run_git(["checkout", "-b", "feature"], tmp_path)

    client = GitClient(tmp_path)
    branches = client.branches()

    assert set(branches) == {"main", "feature"}


def test_tags_return_all_tags(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    run_git(["tag", "v0.1.0"], tmp_path)

    run_git(["checkout", "-b", "feature"], tmp_path)
    run_git(["tag", "v0.2.0"], tmp_path)

    client = GitClient(tmp_path)
    tags = client.tags()

    assert set(tags) == {"v0.1.0", "v0.2.0"}


def test_merge_base_return_latest_commit_hash(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    (tmp_path / "second.txt").write_text("second commit")
    run_git(["add", "second.txt"], tmp_path)
    run_git(["commit", "-m", "second commit"], tmp_path)
    expected = run_git(["rev-parse", "HEAD"], tmp_path)

    run_git(["checkout", "-b", "feature"], tmp_path)
    (tmp_path / "feature.txt").write_text("feature change")
    run_git(["add", "feature.txt"], tmp_path)
    run_git(["commit", "-m", "third commit from feature"], tmp_path)

    run_git(["checkout", "main"], tmp_path)
    (tmp_path / "main.txt").write_text("main change")
    run_git(["add", "main.txt"], tmp_path)
    run_git(["commit", "-m", "third commit from main"], tmp_path)

    client = GitClient(tmp_path)

    assert client.merge_base("main", "feature") == expected.stdout.strip()


def test_commits_between_return_commit_list(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    run_git(["checkout", "-b", "feature"], tmp_path)

    path = tmp_path / "file.txt"

    path.write_text("feature change")
    run_git(["add", "file.txt"], tmp_path)
    run_git(["commit", "-m", "first commit from feature"], tmp_path)
    feature_commit_1 = run_git(["rev-parse", "HEAD"], tmp_path).stdout.strip()

    path.write_text("feature change again")
    run_git(["add", "file.txt"], tmp_path)
    run_git(["commit", "-m", "second commit from feature"], tmp_path)
    feature_commit_2 = run_git(["rev-parse", "HEAD"], tmp_path).stdout.strip()

    run_git(["checkout", "main"], tmp_path)

    path.write_text("main change")
    run_git(["add", "file.txt"], tmp_path)
    run_git(["commit", "-m", "second commit from main"], tmp_path)

    client = GitClient(tmp_path)
    commits = client.commits_between("main", "feature")

    assert len(commits) == 2

    assert commits[0].hash == feature_commit_2
    assert commits[1].hash == feature_commit_1


def test_changed_files_return_file_list(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    run_git(["checkout", "-b", "feature"], tmp_path)

    (tmp_path / "feature-file1.txt").write_text("feature 1")
    run_git(["add", "feature-file1.txt"], tmp_path)
    run_git(["commit", "-m", "add feature 1 file"], tmp_path)

    (tmp_path / "feature-file2.txt").write_text("feature 2")
    run_git(["add", "feature-file2.txt"], tmp_path)
    run_git(["commit", "-m", "add feature 2 file"], tmp_path)

    run_git(["checkout", "main"], tmp_path)

    (tmp_path / "main.txt").write_text("change from main")
    run_git(["add", "main.txt"], tmp_path)
    run_git(["commit", "-m", "add main file"], tmp_path)

    client = GitClient(tmp_path)

    files = client.changed_files("main", "feature")

    assert set(files) == {
        "feature-file2.txt",
        "feature-file1.txt",
    }


def test_branch_diff_return_changed_context(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    run_git(["checkout", "-b", "feature"], tmp_path)

    (tmp_path / "feature-file1.txt").write_text("feature 1")
    run_git(["add", "feature-file1.txt"], tmp_path)
    run_git(["commit", "-m", "add feature 1 file"], tmp_path)

    (tmp_path / "feature-file2.txt").write_text("feature 2")
    run_git(["add", "feature-file2.txt"], tmp_path)
    run_git(["commit", "-m", "add feature 2 file"], tmp_path)

    run_git(["checkout", "main"], tmp_path)

    (tmp_path / "main.txt").write_text("change from main")
    run_git(["add", "main.txt"], tmp_path)
    run_git(["commit", "-m", "add main file"], tmp_path)

    client = GitClient(tmp_path)

    diff = client.branch_diff("main", "feature")

    assert "feature 1" in diff
    assert "feature 2" in diff
    assert "change from main" not in diff
    assert "feature-file1.txt" in diff
    assert "feature-file2.txt" in diff


def test_default_branch_returns_origin_default_branch(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"

    repo.mkdir()
    remote.mkdir()

    run_git(
        ["init", "--bare", "--initial-branch=main"],
        remote,
    )

    init_git_repo_with_initial_commit(repo)

    run_git(
        ["remote", "add", "origin", str(remote)],
        repo,
    )
    run_git(
        ["push", "-u", "origin", "main"],
        repo,
    )
    run_git(
        ["remote", "set-head", "origin", "main"],
        repo,
    )

    client = GitClient(repo)

    assert client.default_branch() == "main"


def test_default_branch_returns_origin_develop(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"

    repo.mkdir()
    remote.mkdir()

    run_git(
        ["init", "--bare", "--initial-branch=main"],
        remote,
    )

    init_git_repo_with_initial_commit(repo)

    run_git(
        ["remote", "add", "origin", str(remote)],
        repo,
    )
    run_git(
        ["push", "-u", "origin", "main"],
        repo,
    )
    run_git(
        ["checkout", "-b", "develop"],
        repo,
    )
    run_git(
        ["push", "-u", "origin", "develop"],
        repo,
    )
    run_git(
        ["remote", "set-head", "origin", "develop"],
        repo,
    )

    client = GitClient(repo)

    assert client.default_branch() == "develop"


def test_default_branch_returns_none_when_origin_head_missing(
    tmp_path: Path,
) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    client = GitClient(tmp_path)

    assert client.default_branch() is None


def test_default_branch_queries_remote_when_origin_head_missing(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"

    repo.mkdir()
    remote.mkdir()

    run_git(
        ["init", "--bare", "--initial-branch=main"],
        remote,
    )

    init_git_repo_with_initial_commit(repo)

    run_git(
        ["remote", "add", "origin", str(remote)],
        repo,
    )
    run_git(
        ["remote", "set-head", "origin", "--delete"],
        repo,
    )
    run_git(
        ["push", "-u", "origin", "main"],
        repo,
    )

    client = GitClient(repo)

    assert client.default_branch() == "main"


def test_remote_branch_exists_returns_true(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"

    repo.mkdir()
    remote.mkdir()

    run_git(
        ["init", "--bare", "--initial-branch=main"],
        remote,
    )

    init_git_repo_with_initial_commit(repo)

    run_git(
        ["remote", "add", "origin", str(remote)],
        repo,
    )

    run_git(
        ["push", "-u", "origin", "main"],
        repo,
    )

    client = GitClient(repo)

    assert client.remote_branch_exists("main") is True


def test_remote_branch_exists_returns_false_for_missing_branch(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"

    repo.mkdir()
    remote.mkdir()

    run_git(
        ["init", "--bare", "--initial-branch=main"],
        remote,
    )

    init_git_repo_with_initial_commit(repo)

    run_git(
        ["remote", "add", "origin", str(remote)],
        repo,
    )

    run_git(
        ["push", "-u", "origin", "main"],
        repo,
    )

    client = GitClient(repo)

    assert client.remote_branch_exists("feature/missing") is False


def test_remote_branch_commit_returns_commit_hash(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"

    repo.mkdir()
    remote.mkdir()

    run_git(
        ["init", "--bare", "--initial-branch=main"],
        remote,
    )

    init_git_repo_with_initial_commit(repo)

    run_git(
        ["remote", "add", "origin", str(remote)],
        repo,
    )

    run_git(
        ["push", "-u", "origin", "main"],
        repo,
    )

    expected = run_git(
        ["rev-parse", "HEAD"],
        repo,
    ).stdout.strip()

    client = GitClient(repo)

    assert client.remote_branch_commit("main") == expected


def test_remote_branch_commit_returns_none_for_missing_branch(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"

    repo.mkdir()
    remote.mkdir()

    run_git(
        ["init", "--bare", "--initial-branch=main"],
        remote,
    )

    init_git_repo_with_initial_commit(repo)

    run_git(
        ["remote", "add", "origin", str(remote)],
        repo,
    )

    run_git(
        ["push", "-u", "origin", "main"],
        repo,
    )

    client = GitClient(repo)

    assert client.remote_branch_commit("feature/missing") is None


def test_has_commits_is_false_in_a_new_repository(tmp_path: Path) -> None:
    init_git_repo(tmp_path)

    assert GitClient(tmp_path).has_commits() is False


def test_has_commits_is_true_after_the_first_commit(tmp_path: Path) -> None:
    init_git_repo_with_initial_commit(tmp_path)

    assert GitClient(tmp_path).has_commits() is True


def test_recent_commits_is_empty_in_a_new_repository(tmp_path: Path) -> None:
    """Regression: `git log` exits 128 when there are no commits yet."""

    init_git_repo(tmp_path)

    assert GitClient(tmp_path).recent_commits() == []


def test_commit_subjects_containing_a_tab_are_parsed(tmp_path: Path) -> None:
    """Regression: a tab in a subject broke the tab-separated git log parsing."""

    init_git_repo_with_initial_commit(tmp_path)
    run_git(["switch", "-c", "feature"], tmp_path)
    (tmp_path / "a.txt").write_text("a")
    run_git(["add", "a.txt"], tmp_path)
    run_git(["commit", "-m", "fix:\tsubject with a tab"], tmp_path)
    client = GitClient(tmp_path)

    assert client.recent_commits(limit=1)[0].message == "fix:\tsubject with a tab"
    assert [c.message for c in client.commits_between("main", "feature")] == [
        "fix:\tsubject with a tab"
    ]


def staged_repo(tmp_path: Path) -> GitClient:
    init_git_repo_with_initial_commit(tmp_path)
    (tmp_path / "change.txt").write_text("change\n")
    run_git(["add", "change.txt"], tmp_path)
    return GitClient(tmp_path)


def head_message(path: Path) -> str:
    return run_git(["log", "-1", "--format=%B"], path).stdout.rstrip("\n")


def test_commit_stores_the_message_exactly(tmp_path: Path) -> None:
    message = (
        "feat(api)!: drop v1 endpoints\n\n"
        "- Remove the v1 router.\n"
        "- Update clients.\n\n"
        "BREAKING CHANGE: v1 is gone.\n"
        "Refs: #12"
    )

    staged_repo(tmp_path).commit(message)

    assert head_message(tmp_path) == message


def test_commit_passes_the_message_through_stdin_not_arguments(tmp_path: Path) -> None:
    client = staged_repo(tmp_path)
    calls: list[dict] = []
    real_run = subprocess.run

    def recording_run(command, **kwargs):
        calls.append({"command": command, "input": kwargs.get("input")})
        return real_run(command, **kwargs)

    with patch("diffsage.git.client.subprocess.run", side_effect=recording_run):
        client.commit("fix: secret-looking subject")

    assert calls[-1]["command"] == ["git", "commit", "-F", "-"]
    assert calls[-1]["input"] == "fix: secret-looking subject"


def test_commit_keeps_non_ascii_text(tmp_path: Path) -> None:
    """Git uses UTF-8; without an explicit encoding, Windows would use its code page."""

    message = "docs: résumé → naïve café ✓"

    staged_repo(tmp_path).commit(message)

    assert head_message(tmp_path) == message


def test_commit_accepts_a_message_longer_than_the_windows_command_line(tmp_path: Path) -> None:
    """Windows limits a command line to 32,767 characters; -m arguments hit that limit."""

    body = "\n".join(f"- Change number {index}." for index in range(3_000))
    message = f"chore: large change\n\n{body}"
    assert len(message) > 40_000

    staged_repo(tmp_path).commit(message)

    assert head_message(tmp_path) == message


def commit_count(path: Path) -> int:
    return int(run_git(["rev-list", "--count", "HEAD"], path).stdout.strip())


def test_commit_rejected_by_a_hook_reports_the_hook_output(tmp_path: Path) -> None:
    """Regression: the hook's explanation was dropped and users saw an unexpected error."""

    client = staged_repo(tmp_path)
    install_failing_pre_commit_hook(tmp_path, "lint: trailing whitespace in app.py line 3")

    with pytest.raises(CommitFailedError) as error:
        client.commit("feat: add app")

    assert str(error.value) == (
        "git commit failed. Nothing was committed; the message is shown above.\n"
        "lint: trailing whitespace in app.py line 3"
    )
    assert commit_count(tmp_path) == 1


def test_commit_failure_reported_on_stdout_is_shown(tmp_path: Path) -> None:
    """Some git failures, such as "nothing to commit", are printed to stdout."""

    init_git_repo_with_initial_commit(tmp_path)

    with pytest.raises(CommitFailedError, match="nothing to commit"):
        GitClient(tmp_path).commit("chore: nothing staged")


def test_silent_commit_failure_reports_the_exit_status(tmp_path: Path) -> None:
    client = staged_repo(tmp_path)
    failure = subprocess.CalledProcessError(128, ["git", "commit"], output="", stderr="")

    with (
        patch("diffsage.git.client.subprocess.run", side_effect=failure),
        pytest.raises(CommitFailedError, match="git exited with status 128."),
    ):
        client.commit("feat: add app")


def repo_with_origin(tmp_path: Path) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    remote = tmp_path / "remote.git"
    repo.mkdir()
    remote.mkdir()
    run_git(["init", "--bare", "--initial-branch=main"], remote)
    init_git_repo_with_initial_commit(repo)
    run_git(["remote", "add", "origin", str(remote)], repo)
    run_git(["push", "-u", "origin", "main"], repo)
    return repo, remote


def test_remote_has_branch_tells_missing_apart_from_unreachable(tmp_path: Path) -> None:
    repo, remote = repo_with_origin(tmp_path)
    client = GitClient(repo)

    assert client.remote_has_branch("main") is True
    assert client.remote_has_branch("feature/missing") is False

    run_git(["remote", "set-url", "origin", str(tmp_path / "gone.git")], repo)

    assert GitClient(repo).remote_has_branch("main") is None


def test_remote_has_branch_matches_the_whole_branch_name(tmp_path: Path) -> None:
    """A branch is matched by its whole name, not as the end of another (release/main)."""

    repo, _remote = repo_with_origin(tmp_path)
    run_git(["push", "origin", "main:release/candidate"], repo)

    assert GitClient(repo).remote_has_branch("candidate") is False


def test_remote_heads_fetch_every_branch_of_origin_in_one_connection(tmp_path: Path) -> None:
    repo, remote = repo_with_origin(tmp_path)
    run_git(["push", "origin", "main:develop"], repo)
    # Pushing records origin/develop locally; remove it so only the fetch can bring it back.
    run_git(["update-ref", "-d", "refs/remotes/origin/develop"], repo)
    client = GitClient(repo)

    heads = client.remote_heads()

    assert set(heads) == {"main", "develop"}
    assert client.ref_exists("refs/remotes/origin/develop") is True


def test_remote_heads_drop_branches_deleted_on_origin(tmp_path: Path) -> None:
    repo, remote = repo_with_origin(tmp_path)
    run_git(["push", "origin", "main:old"], repo)
    run_git(["branch", "-D", "old"], remote)

    assert "old" not in GitClient(repo).remote_heads()


def test_remote_heads_report_gits_reason_when_origin_is_unreachable(tmp_path: Path) -> None:
    repo, _remote = repo_with_origin(tmp_path)
    run_git(["remote", "set-url", "origin", str(tmp_path / "gone.git")], repo)
    client = GitClient(repo)

    assert client.remote_heads() is None
    assert client.remote_problem


def test_is_ancestor_answers_yes_no_or_unknown(tmp_path: Path) -> None:
    repo, _remote = repo_with_origin(tmp_path)
    client = GitClient(repo)
    first = client.current_commit()
    (repo / "next.txt").write_text("next\n")
    run_git(["add", "next.txt"], repo)
    run_git(["commit", "-m", "next"], repo)
    second = client.current_commit()

    assert client.is_ancestor(first, second) is True
    assert client.is_ancestor(second, first) is False
    assert client.is_ancestor("0" * 40, second) is None


def test_remote_heads_are_read_from_origin_once_per_client(tmp_path: Path) -> None:
    """One fetch answers every branch question of a command, instead of one connection
    each: over SSH, each connection may ask for a key's passphrase."""

    repo, _remote = repo_with_origin(tmp_path)
    client = GitClient(repo)

    with patch.object(client, "_run_git_command", wraps=client._run_git_command) as run:
        assert client.remote_has_branch("main") is True
        assert client.remote_branch_commit("main") == client.current_commit()
        assert client.remote_has_branch("missing") is False

    commands = [call.args[0][0] for call in run.call_args_list]
    assert commands.count("fetch") == 1
    assert "ls-remote" not in commands
