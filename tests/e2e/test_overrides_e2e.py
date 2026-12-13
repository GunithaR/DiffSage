"""End-to-end tests for per-run configuration flags (--provider, --model, --profile,
--timeout, --max-retries): the top layer, above DIFFSAGE_* variables, for one run only."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.config.paths import get_credentials_path, get_global_config_path
from diffsage.exit_codes import ExitCode
from diffsage.models.credentials import Credential
from diffsage.storage.credentials_repository import CredentialsRepository
from tests.fakes import FakeProvider
from tests.helpers import run_git

runner = CliRunner()


def flat(output: str) -> str:
    return " ".join(output.split())


class Used:
    """What the AI provider was created with."""

    settings = None
    credential = None


@pytest.fixture
def provider(monkeypatch) -> tuple[FakeProvider, type[Used]]:
    fake = FakeProvider()

    def create(settings, credential):
        Used.settings, Used.credential = settings, credential
        return fake

    monkeypatch.setattr("diffsage.services.ai_service.create_provider", create)
    return fake, Used


@pytest.fixture
def stored_keys() -> None:
    repository = CredentialsRepository(get_credentials_path())
    repository.save(Credential("gemini", "default", "default-key"))
    repository.save(Credential("gemini", "paid", "paid-key"))


def stage_file(repo: Path) -> None:
    (repo / "greeting.py").write_text("print('hello')\n")
    run_git(["add", "greeting.py"], repo)


@pytest.mark.usefixtures("stored_keys")
def test_flags_win_over_environment_and_files(git_repo, provider, monkeypatch) -> None:
    fake, used = provider
    runner.invoke(app, ["config", "set", "model", "from-file", "--global"])
    monkeypatch.setenv("DIFFSAGE_AI_MODEL", "from-environment")
    monkeypatch.setenv("DIFFSAGE_TIMEOUT", "45")
    stage_file(git_repo)
    fake.queue("feat: add greeting script")

    result = runner.invoke(
        app,
        ["commit", "--dry-run", "--model", "from-flag", "--timeout", "90", "--max-retries", "0"],
    )

    assert result.exit_code == 0, result.output
    assert fake.requests[0].model == "from-flag"
    assert (used.settings.timeout, used.settings.max_retries) == (90, 0)


@pytest.mark.usefixtures("stored_keys")
def test_profile_flag_picks_the_stored_profile(git_repo, provider) -> None:
    fake, used = provider
    stage_file(git_repo)
    fake.queue("feat: add greeting script")

    runner.invoke(app, ["commit", "--dry-run", "--profile", "PAID"])

    assert used.credential == Credential("gemini", "paid", "paid-key")


@pytest.mark.usefixtures("stored_keys")
def test_ask_and_pr_take_the_flags_too(git_repo, git_remote, provider, fake_gh) -> None:  # noqa: ARG001
    fake, used = provider
    fake.queue("An answer.")

    runner.invoke(app, ["ask", "hi", "--model", "ask-model"])

    assert fake.requests[-1].model == "ask-model"

    run_git(["switch", "-c", "feature/x"], git_repo)
    stage_file(git_repo)
    run_git(["commit", "-m", "feat: add greeting script"], git_repo)
    run_git(["push", "-u", "origin", "feature/x"], git_repo)
    fields = ["title", "summary", "why"]
    fake.queue(
        json.dumps(
            {
                **dict.fromkeys(fields, "x"),
                **dict.fromkeys(
                    ["changes", "testing", "risks", "reviewer_focus", "breaking_changes"], []
                ),
            }
        )
    )

    result = runner.invoke(app, ["pr", "--dry-run", "--model", "pr-model", "--timeout", "120"])

    assert result.exit_code == 0, result.output
    assert fake.requests[-1].model == "pr-model"
    assert used.settings.timeout == 120


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--timeout", "0"], "--timeout: Input should be greater than or equal to 1"),
        (["--max-retries", "11"], "--max-retries: Input should be less than or equal to 10"),
        (["--provider", "openai"], "--provider: Input should be 'gemini'"),
    ],
)
def test_bad_flag_values_are_usage_errors_naming_the_flag(
    git_repo, provider, args, message
) -> None:
    fake, _used = provider
    stage_file(git_repo)

    result = runner.invoke(app, ["commit", "--dry-run", *args])

    assert result.exit_code == ExitCode.USAGE
    assert f"✗ Invalid value for {message}" in flat(result.output)
    assert fake.requests == []


def test_flags_are_never_saved(isolated_env, git_repo, provider) -> None:  # noqa: ARG001
    fake, _used = provider
    stage_file(git_repo)
    fake.queue("feat: add greeting script")

    runner.invoke(app, ["commit", "--dry-run", "--model", "one-off"])

    assert not get_global_config_path().exists()
    assert not (git_repo / ".diffsage.toml").exists()
    assert "one-off" not in runner.invoke(app, ["config", "get", "model"]).output


def test_config_list_previews_a_run_and_names_the_flags(monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_TIMEOUT", "45")

    result = runner.invoke(app, ["config", "list", "--model", "preview", "--timeout", "60"])

    output = flat(result.output)
    assert result.exit_code == 0, result.output
    assert "environment DIFFSAGE_TIMEOUT" in output
    assert "command line --model, --timeout" in output
    assert "Model preview" in output
    assert "Timeout 60" in output


def test_config_get_json_reports_command_line_sources() -> None:
    result = runner.invoke(app, ["config", "get", "model", "--model", "preview", "--json"])

    document = json.loads(result.stdout)
    assert (document["key"], document["value"]) == ("model", "preview")
    assert document["sources"]["command_line"] == ["--model"]


@pytest.mark.parametrize("scope", ["--local", "--global"])
def test_flags_cannot_be_combined_with_a_single_file(git_repo, scope) -> None:  # noqa: ARG001
    result = runner.invoke(app, ["config", "list", scope, "--model", "x"])

    assert result.exit_code == ExitCode.USAGE
    assert "cannot be combined with --local or --global" in flat(result.output)
