"""End-to-end tests for --json: stdout holds exactly one JSON document, people's output
goes to stderr, and failures are JSON too, with the matching exit code."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()

DRAFT = {
    "title": "Add greeting script",
    "summary": "Adds a script that prints a greeting.",
    "why": "Gives new users a first command to run.",
    "changes": ["Add greeting.py."],
    "testing": [],
    "risks": [],
    "reviewer_focus": [],
    "breaking_changes": [],
}


def stage_file(repo: Path, name: str = "greeting.py", content: str = "print('hello')\n") -> None:
    (repo / name).write_text(content)
    run_git(["add", name], repo)


def head(repo: Path) -> str:
    return run_git(["rev-parse", "HEAD"], repo).stdout.strip()


def json_stdout(result) -> dict:
    """The whole of stdout must be one JSON document."""

    return json.loads(result.stdout)


@pytest.fixture
def no_terminal(monkeypatch) -> None:
    monkeypatch.setattr("diffsage.commands.options.stdin_is_terminal", lambda: False)


@pytest.fixture
def pushed_feature(git_repo: Path, git_remote: Path) -> Path:  # noqa: ARG001 (sets up origin)
    run_git(["switch", "-c", "feature/greeting"], git_repo)
    stage_file(git_repo)
    run_git(["commit", "-m", "feat: add greeting script"], git_repo)
    run_git(["push", "-u", "origin", "feature/greeting"], git_repo)
    return git_repo


# --- commit -------------------------------------------------------------------------


@pytest.mark.usefixtures("no_terminal")
def test_commit_yes_json_runs_without_a_terminal_and_reports_the_commit(
    git_repo, fake_provider
) -> None:
    """The branch goal: `diffsage commit --yes --json` works in CI with no terminal."""

    stage_file(git_repo)
    fake_provider.queue("feat(cli)!: add greeting script\n\nPrints a greeting.")

    result = runner.invoke(app, ["commit", "--yes", "--json"])

    assert result.exit_code == 0, result.output
    assert json_stdout(result) == {
        "ok": True,
        "committed": True,
        "commit": head(git_repo),
        "message": {
            "text": "feat(cli)!: add greeting script\n\nPrints a greeting.",
            "header": "feat(cli)!: add greeting script",
            "type": "feat",
            "scope": "cli",
            "subject": "add greeting script",
            "body": "Prints a greeting.",
            "breaking": True,
        },
        "notices": [],
    }
    assert "Commit created successfully" in result.stderr


def test_commit_dry_run_json_commits_nothing(git_repo, fake_provider) -> None:
    stage_file(git_repo)
    before = head(git_repo)
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit", "--dry-run", "--json"])

    document = json_stdout(result)
    assert result.exit_code == 0
    assert (document["committed"], document["commit"]) == (False, None)
    assert document["message"]["header"] == "feat: add greeting script"
    assert head(git_repo) == before


def test_commit_json_includes_the_notices(git_repo, fake_provider) -> None:
    runner.invoke(app, ["config", "set", "max_diff_characters", "1000", "--global"])
    stage_file(git_repo, "first.py", "# first\n" + "a = 1\n" * 150)
    stage_file(git_repo, "second.py", "# second\n" + "b = 2\n" * 150)
    fake_provider.queue("feat: add two files")

    notices = json_stdout(runner.invoke(app, ["commit", "--dry-run", "--json"]))["notices"]

    assert any("left out: second.py" in notice for notice in notices)
    assert any("max_diff_characters" in notice for notice in notices)


def test_commit_json_without_yes_or_dry_run_is_a_usage_error(git_repo, fake_provider) -> None:
    stage_file(git_repo)

    result = runner.invoke(app, ["commit", "--json"])

    assert result.exit_code == ExitCode.USAGE
    assert json_stdout(result)["error"] == {
        "code": 2,
        "kind": "usage",
        "message": "diffsage commit --json needs --yes or --dry-run: a prompt cannot be "
        "answered while the result is printed as JSON.",
    }
    assert fake_provider.requests == []


@pytest.mark.usefixtures("fake_provider")
def test_commit_json_error_outside_a_repository(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["commit", "--yes", "--json"])

    assert result.exit_code == ExitCode.GIT
    assert json_stdout(result) == {
        "ok": False,
        "error": {"code": 5, "kind": "git", "message": "Not inside a Git repository."},
    }
    assert "✗ Not inside a Git repository." in result.stderr


def test_broken_configuration_is_reported_as_json(isolated_env) -> None:
    """The configuration is first read before the command starts; the command must still
    report the problem as JSON."""

    isolated_env.config_dir.mkdir(parents=True, exist_ok=True)
    (isolated_env.config_dir / "config.toml").write_text("[network]\ntimeout = 0\n")

    result = runner.invoke(app, ["commit", "--yes", "--json"])

    document = json_stdout(result)
    assert result.exit_code == ExitCode.CONFIGURATION
    assert document["ok"] is False
    assert document["error"]["kind"] == "configuration"
    assert "timeout" in document["error"]["message"]


def test_unexpected_error_is_reported_as_json(git_repo, fake_provider, monkeypatch) -> None:
    stage_file(git_repo)
    fake_provider.queue("feat: add greeting script")
    monkeypatch.setattr(
        "diffsage.commands.commit.CommitMessageParser.parse",
        lambda _message: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    result = runner.invoke(app, ["commit", "--yes", "--json"])

    assert result.exit_code == ExitCode.ERROR
    assert json_stdout(result)["error"]["kind"] == "error"
    assert "boom" not in result.stdout


# --- pr -----------------------------------------------------------------------------


@pytest.mark.usefixtures("pushed_feature", "no_terminal")
def test_pr_yes_json_reports_the_created_pull_request(fake_provider, fake_gh) -> None:
    fake_provider.queue(json.dumps(DRAFT))

    result = runner.invoke(app, ["pr", "--yes", "--json"])

    document = json_stdout(result)
    assert result.exit_code == 0, result.output
    assert document["ok"] is True
    assert document["created"] is True
    assert document["url"] == "https://github.com/example/repo/pull/1"
    assert (document["base"], document["head"]) == ("main", "feature/greeting")
    assert document["title"] == "Add greeting script"
    assert document["body"] == fake_gh.bodies[0]
    assert "Pull request created successfully" in result.stderr


@pytest.mark.usefixtures("git_remote")
def test_pr_dry_run_json_returns_the_filled_template(git_repo, fake_provider, fake_gh) -> None:
    (git_repo / ".github").mkdir()
    (git_repo / ".github" / "pull_request_template.md").write_text("## What\n<!-- describe -->\n")
    run_git(["add", ".github"], git_repo)
    run_git(["commit", "-m", "chore: add template"], git_repo)
    run_git(["push", "origin", "main"], git_repo)
    run_git(["switch", "-c", "feature/greeting"], git_repo)
    stage_file(git_repo)
    run_git(["commit", "-m", "feat: add greeting script"], git_repo)
    run_git(["push", "-u", "origin", "feature/greeting"], git_repo)
    fake_provider.queue(json.dumps({"title": "Add greeting", "body": "## What\nAdds a greeting."}))

    result = runner.invoke(app, ["pr", "--dry-run", "--json"])

    document = json_stdout(result)
    assert result.exit_code == 0, result.output
    assert (document["created"], document["url"]) == (False, None)
    assert document["body"] == "## What\nAdds a greeting."
    assert document["notices"] == [
        "Filling in the repository's pull request template (.github/pull_request_template.md)."
    ]
    assert fake_gh.bodies == []


@pytest.mark.usefixtures("pushed_feature")
def test_pr_json_error_when_a_pull_request_is_already_open(fake_provider, fake_gh) -> None:
    url = "https://github.com/example/repo/pull/9"
    fake_gh.configure(open_prs=[{"url": url, "head": "feature/greeting", "base": "main"}])

    result = runner.invoke(app, ["pr", "--yes", "--json"])

    assert result.exit_code == ExitCode.GITHUB
    assert json_stdout(result)["error"] == {
        "code": 8,
        "kind": "github",
        "message": f"A pull request from 'feature/greeting' into 'main' is already open: {url}",
    }
    assert fake_provider.requests == []


# --- config, auth list, doctor ----------------------------------------------------------


def write_global_config(isolated_env, text: str) -> Path:
    isolated_env.config_dir.mkdir(parents=True, exist_ok=True)
    path = isolated_env.config_dir / "config.toml"
    path.write_text(text)
    return path


def test_config_list_json_shows_values_and_where_they_came_from(isolated_env, monkeypatch) -> None:
    path = write_global_config(isolated_env, '[ai]\nmodel = "gemini-pro"\n')
    monkeypatch.setenv("DIFFSAGE_TIMEOUT", "60")

    result = runner.invoke(app, ["config", "list", "--json"])

    document = json_stdout(result)
    assert result.exit_code == 0, result.output
    assert document["scope"] == "resolved"
    assert document["values"]["model"] == "gemini-pro"
    assert document["values"]["timeout"] == 60
    assert document["values"]["max_diff_characters"] == 100_000
    assert document["sources"] == {
        "global": str(path),
        "local": None,
        "environment": ["DIFFSAGE_TIMEOUT"],
        "command_line": [],
    }


def test_config_list_global_json_shows_a_broken_file_as_written(isolated_env) -> None:
    path = write_global_config(isolated_env, "[network]\ntimeout = 0\n")

    result = runner.invoke(app, ["config", "list", "--global", "--json"])

    document = json_stdout(result)
    assert result.exit_code == 0, result.output
    assert (document["scope"], document["path"]) == ("global", str(path))
    assert document["values"]["timeout"] == 0


def test_config_get_json(monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_MAX_RETRIES", "5")

    document = json_stdout(runner.invoke(app, ["config", "get", "max_retries", "--json"]))

    assert (document["key"], document["value"]) == ("max_retries", 5)
    assert document["sources"]["environment"] == ["DIFFSAGE_MAX_RETRIES"]


def test_config_get_unknown_key_is_a_json_error() -> None:
    result = runner.invoke(app, ["config", "get", "colour", "--json"])

    assert result.exit_code == ExitCode.CONFIGURATION
    assert json_stdout(result)["error"] == {
        "code": 3,
        "kind": "configuration",
        "message": "Unknown configuration key: 'colour'",
    }


@pytest.mark.usefixtures("credential")
def test_auth_list_json_never_includes_any_part_of_a_key(monkeypatch) -> None:
    result = runner.invoke(app, ["auth", "list", "--json"])

    assert result.exit_code == 0, result.output
    assert json_stdout(result) == {
        "ok": True,
        "credentials": [{"provider": "gemini", "name": "default"}],
        "environment_key": False,
    }
    # Not the key, and not the first or last characters the human view shows.
    assert "test-api-key" not in result.stdout
    assert "test" not in result.stdout.replace('"ok"', "")

    monkeypatch.setenv("DIFFSAGE_API_KEY", "from-ci")
    with_environment = runner.invoke(app, ["auth", "list", "--json"])

    assert json_stdout(with_environment)["environment_key"] is True
    assert "from-ci" not in with_environment.stdout


@pytest.mark.usefixtures("git_repo", "credential", "fake_gh")
def test_doctor_json_reports_every_check() -> None:
    result = runner.invoke(app, ["doctor", "--json"])

    document = json_stdout(result)
    assert result.exit_code == 0, result.output
    assert document["ok"] is True
    assert {check["name"]: check["status"] for check in document["checks"]} == {
        "Git": "ok",
        "Repository": "ok",
        "Configuration": "ok",
        "API key": "ok",
        "Credentials file": "ok",
        "GitHub CLI": "ok",
    }
    assert set(document["checks"][0]) == {"name", "status", "detail", "fix"}
    assert document["settings"]["provider"] == "gemini"
    assert document["configuration_error"] is None
    assert document["log_file"].endswith("diffsage.log")


@pytest.mark.usefixtures("fake_gh")
def test_doctor_json_reports_a_broken_configuration(isolated_env) -> None:
    write_global_config(isolated_env, "[network]\ntimeout = 0\n")

    result = runner.invoke(app, ["doctor", "--json"])

    document = json_stdout(result)
    assert result.exit_code == ExitCode.CONFIGURATION, result.output
    assert document["ok"] is False
    configuration = next(check for check in document["checks"] if check["name"] == "Configuration")
    assert configuration["status"] == "error"
    assert "timeout" in configuration["detail"]
    assert "timeout" in document["configuration_error"]
