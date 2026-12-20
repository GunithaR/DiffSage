"""End-to-end tests for `diffsage commit`: real CLI, real Git repository, fake AI provider."""

import json
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.commands.error_handler import UNEXPECTED_ERROR_MESSAGE
from diffsage.exceptions import (
    InvalidRequestError,
    ProviderError,
    RateLimitError,
    ResponseTruncatedError,
)
from diffsage.exit_codes import ExitCode
from tests.helpers import install_failing_pre_commit_hook, run_git

runner = CliRunner()


def flat(output: str) -> str:
    """Join lines, because Rich wraps long messages."""

    return " ".join(output.split())


def stage_file(repo: Path, name: str, content: str) -> None:
    (repo / name).write_text(content)
    run_git(["add", name], repo)


def head_message(repo: Path) -> str:
    return run_git(["log", "-1", "--format=%B"], repo).stdout.strip()


def commit_count(repo: Path) -> int:
    return int(run_git(["rev-list", "--count", "HEAD"], repo).stdout.strip())


def test_commit_accepts_generated_subject(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == 0, result.output
    assert "Commit created successfully" in result.output
    assert head_message(git_repo) == "feat: add greeting script"
    assert commit_count(git_repo) == 2


def test_commit_keeps_subject_and_body(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue(
        "feat(cli): add greeting\n\n- Add greeting script.\n- Print a welcome line."
    )

    result = runner.invoke(app, ["commit"], input="\n")

    assert result.exit_code == 0, result.output
    assert head_message(git_repo) == (
        "feat(cli): add greeting\n\n- Add greeting script.\n- Print a welcome line."
    )


def test_commit_prompt_contains_staged_diff(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello from the staged diff')\n")
    fake_provider.queue("feat: add greeting script")

    runner.invoke(app, ["commit"], input="y\n")

    assert len(fake_provider.prompts) == 1
    assert "hello from the staged diff" in fake_provider.prompts[0]
    assert "Branch:\nmain" in fake_provider.prompts[0]


def test_commit_cancel_creates_no_commit(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit"], input="n\n")

    assert result.exit_code == 0, result.output
    assert "Cancelled" in result.output
    assert commit_count(git_repo) == 1


def test_commit_regenerate_uses_second_message(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: first attempt", "feat: second attempt")

    result = runner.invoke(app, ["commit"], input="r\ny\n")

    assert result.exit_code == 0, result.output
    assert len(fake_provider.prompts) == 2
    assert head_message(git_repo) == "feat: second attempt"


def test_commit_rejects_invalid_option_then_commits(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit"], input="x\ny\n")

    assert result.exit_code == 0, result.output
    assert "Invalid option" in result.output
    assert commit_count(git_repo) == 2


@pytest.mark.usefixtures("git_repo")
def test_commit_without_staged_changes_exits_without_calling_ai(fake_provider) -> None:
    result = runner.invoke(app, ["commit"])

    assert result.exit_code == ExitCode.GIT
    assert "No staged changes found" in result.output
    assert fake_provider.requests == []


def test_commit_outside_git_repository_exits(tmp_path, monkeypatch, fake_provider) -> None:
    outside = tmp_path / "not-a-repo"
    outside.mkdir()
    monkeypatch.chdir(outside)

    result = runner.invoke(app, ["commit"])

    assert result.exit_code == ExitCode.GIT
    assert "Not inside a Git repository" in result.output
    assert fake_provider.requests == []


@pytest.mark.usefixtures("isolated_env")
def test_commit_without_credential_exits(git_repo) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")

    result = runner.invoke(app, ["commit"])

    assert result.exit_code == ExitCode.CREDENTIALS
    assert "Credential not found for provider 'gemini'" in result.output


def test_commit_reports_unparseable_ai_message(git_repo, fake_provider) -> None:
    """Regression: an AI reply without '<type>: <subject>' was reported as unexpected."""

    stage_file(git_repo, "greeting.py", "print('hello')\n")
    # Asked once more after the first unusable reply; unusable again, it is reported.
    fake_provider.queue("Here is a summary of your change", "Still just a summary")

    result = runner.invoke(app, ["commit"])

    assert result.exit_code == ExitCode.AI_OUTPUT
    assert "✗ The first line must look like '<type>[(scope)][!]: <subject>'" in result.output
    assert "Got: 'Still just a summary'" in result.output
    assert "still breaks the rules" not in result.output  # said once, by the command
    assert len(fake_provider.prompts) == 2
    assert UNEXPECTED_ERROR_MESSAGE not in result.output
    assert commit_count(git_repo) == 1


def test_commit_reports_missing_editor(git_repo, fake_provider, monkeypatch) -> None:
    """Regression: a missing editor raised RuntimeError, reported as unexpected."""

    monkeypatch.setenv("GIT_EDITOR", "diffsage-missing-editor")
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit"], input="e\n")

    assert result.exit_code == 1
    assert '✗ Unable to launch "diffsage-missing-editor".' in result.output
    assert UNEXPECTED_ERROR_MESSAGE not in result.output
    assert commit_count(git_repo) == 1


GOOGLE_KEY = "AIzaSyA1234567890abcdefghijklmnopqrstuv"


def test_commit_never_sends_secrets_to_the_ai(git_repo, fake_provider) -> None:
    stage_file(git_repo, "settings.py", f'GEMINI_KEY = "{GOOGLE_KEY}"\n')
    stage_file(git_repo, ".env", "STRIPE_SECRET=sk_live_abcdefgh\n")
    stage_file(git_repo, "package-lock.json", '{"lockfileVersion": 3}\n')
    fake_provider.queue("chore: add settings")

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == 0, result.output
    prompt = fake_provider.prompts[0]
    assert GOOGLE_KEY not in prompt
    assert "sk_live_abcdefgh" not in prompt
    assert "lockfileVersion" not in prompt
    assert "Diff Notes:" in prompt
    assert (
        "! 1 value(s) that looked like secrets were replaced with [REDACTED] in: settings.py"
        in result.output
    )
    assert "! Contents of files that may hold secrets were not sent: .env" in result.output
    assert "! Lockfile contents were not sent: package-lock.json" in result.output


def test_commit_with_a_clean_diff_has_no_notes_or_warnings(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == 0, result.output
    assert "Diff Notes:" not in fake_provider.prompts[0]
    assert "!" not in result.output


def test_commit_works_for_first_commit_in_empty_repository(empty_git_repo, fake_provider) -> None:
    """Regression: `git log` fails in a repository with no commits, which crashed commit."""

    stage_file(empty_git_repo, "README.md", "# New project\n")
    fake_provider.queue("chore: initial commit")

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == 0, result.output
    assert head_message(empty_git_repo) == "chore: initial commit"
    assert "Recent Commits:" in fake_provider.prompts[0]


def test_commit_strips_code_fences_and_preamble_from_the_ai_reply(git_repo, fake_provider) -> None:
    """Regression: fenced replies were rejected; once accepted, the raw text (fences and
    all) would have been committed."""

    stage_file(git_repo, "banner.py", "print('banner')\n")
    fake_provider.queue(
        "Here is a commit message for your changes:\n\n```text\nfeat(ui): add banner\n\n"
        "- Add banner script.\n```\n"
    )

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == 0, result.output
    assert head_message(git_repo) == "feat(ui): add banner\n\n- Add banner script."


def test_commit_keeps_the_breaking_change_marker(git_repo, fake_provider) -> None:
    stage_file(git_repo, "api.py", "def v2(): ...\n")
    fake_provider.queue("feat(api)!: drop v1 endpoints\n\nBREAKING CHANGE: v1 is removed.")

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == 0, result.output
    assert "Breaking" in result.output
    assert (
        head_message(git_repo) == "feat(api)!: drop v1 endpoints\n\nBREAKING CHANGE: v1 is removed."
    )


def test_edit_starts_from_the_cleaned_message(
    git_repo, fake_provider, tmp_path, monkeypatch
) -> None:
    seen = tmp_path / "seen.txt"
    editor = tmp_path / "editor.py"
    editor.write_text(f"import shutil, sys\nshutil.copy(sys.argv[1], {str(seen)!r})\n")
    python = sys.executable.replace("\\", "/")
    monkeypatch.setenv("GIT_EDITOR", f'"{python}" "{editor.as_posix()}"')
    stage_file(git_repo, "banner.py", "print('banner')\n")
    fake_provider.queue("```\nfeat(ui): add banner\n```")

    result = runner.invoke(app, ["commit"], input="e\ny\n")

    assert result.exit_code == 0, result.output
    assert seen.read_text() == "feat(ui): add banner"
    assert head_message(git_repo) == "feat(ui): add banner"


def test_commit_rejected_by_a_hook_shows_why(git_repo, fake_provider) -> None:
    stage_file(git_repo, "app.py", "x = 1  \n")
    install_failing_pre_commit_hook(git_repo, "lint: trailing whitespace in app.py line 1")
    fake_provider.queue("feat: add app")

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == ExitCode.GIT
    assert "✗ git commit failed. Nothing was committed" in result.output
    assert "lint: trailing whitespace in app.py line 1" in result.output
    assert UNEXPECTED_ERROR_MESSAGE not in result.output
    assert commit_count(git_repo) == 1


def scripted_editor(tmp_path: Path, monkeypatch, outputs: list[str]) -> Path:
    """Set GIT_EDITOR to an editor that writes outputs[n] on its n-th run and saves what it was
    opened with to received/<n>.txt."""

    received = tmp_path / "received"
    received.mkdir()
    script = tmp_path / "editor.py"
    script.write_text(
        "import json, shutil, sys\n"
        "from pathlib import Path\n"
        f"received = Path({str(received)!r})\n"
        "run = len(list(received.iterdir()))\n"
        "shutil.copy(sys.argv[1], received / f'{run}.txt')\n"
        f"outputs = json.loads({json.dumps(json.dumps(outputs))})\n"
        "Path(sys.argv[1]).write_text(outputs[run], encoding='utf-8')\n"
    )
    python = sys.executable.replace("\\", "/")
    monkeypatch.setenv("GIT_EDITOR", f'"{python}" "{script.as_posix()}"')
    return received


def test_invalid_edit_is_kept_and_reopened(git_repo, fake_provider, tmp_path, monkeypatch) -> None:
    """Regression: an edit that did not parse ended the command and was lost."""

    received = scripted_editor(tmp_path, monkeypatch, ["wip: half done", "feat: done properly"])
    stage_file(git_repo, "app.py", "x = 1\n")
    fake_provider.queue("feat: add app")

    result = runner.invoke(app, ["commit"], input="e\ne\ny\n")

    assert result.exit_code == 0, result.output
    assert "✗ 'wip' is not a Conventional Commit type" in result.output
    assert "! Your edit was kept. Press E to continue editing it." in flat(result.output)
    assert (received / "0.txt").read_text() == "feat: add app"
    assert (received / "1.txt").read_text() == "wip: half done"
    assert head_message(git_repo) == "feat: done properly"
    assert len(fake_provider.prompts) == 1


def test_y_after_an_invalid_edit_commits_the_unchanged_message(
    git_repo, fake_provider, tmp_path, monkeypatch
) -> None:
    scripted_editor(tmp_path, monkeypatch, ["not a commit message"])
    stage_file(git_repo, "app.py", "x = 1\n")
    fake_provider.queue("feat: add app")

    result = runner.invoke(app, ["commit"], input="e\ny\n")

    assert result.exit_code == 0, result.output
    assert head_message(git_repo) == "feat: add app"


def test_unusable_regeneration_keeps_the_previous_message(git_repo, fake_provider) -> None:
    """Regression: an unparseable reply on regenerate ended the command."""

    stage_file(git_repo, "app.py", "x = 1\n")
    fake_provider.queue(
        "feat: add app", "Sorry, I cannot help with that.", "Sorry, I still cannot help."
    )

    result = runner.invoke(app, ["commit"], input="r\ny\n")

    assert result.exit_code == 0, result.output
    assert "! The new suggestion could not be used." in flat(result.output)
    assert head_message(git_repo) == "feat: add app"


def test_valid_edit_clears_the_kept_edit(git_repo, fake_provider, tmp_path, monkeypatch) -> None:
    received = scripted_editor(tmp_path, monkeypatch, ["wip: x", "fix: first fix", "fix: second"])
    stage_file(git_repo, "app.py", "x = 1\n")
    fake_provider.queue("feat: add app")

    result = runner.invoke(app, ["commit"], input="e\ne\ne\ny\n")

    assert result.exit_code == 0, result.output
    assert (received / "2.txt").read_text() == "fix: first fix"
    assert head_message(git_repo) == "fix: second"


def test_only_staged_changes_are_sent_to_the_ai(git_repo, fake_provider) -> None:
    """Regression: unstaged work was sent too, so messages described changes that were not
    being committed, and code left out of the commit still reached the provider."""

    stage_file(git_repo, "feature.py", "print('staged feature')\n")
    (git_repo / "README.md").write_text("# DiffSage\n\nunstaged draft notes\n")
    (git_repo / "scratch.py").write_text("print('untracked experiment')\n")
    fake_provider.queue("feat: add feature")

    result = runner.invoke(app, ["commit"], input="y\n")

    assert result.exit_code == 0, result.output
    prompt = fake_provider.prompts[0]
    assert "staged feature" in prompt
    assert "unstaged draft notes" not in prompt
    assert "untracked experiment" not in prompt
    assert "Unstaged" not in prompt


def test_cancelled_edit_keeps_the_message(git_repo, fake_provider, monkeypatch) -> None:
    """Quitting the editor with an error (for example :cq in vim) cancels the edit."""

    python = sys.executable.replace("\\", "/")
    monkeypatch.setenv("GIT_EDITOR", f'"{python}" -c "import sys; sys.exit(1)"')
    stage_file(git_repo, "app.py", "x = 1\n")
    fake_provider.queue("feat: add app")

    result = runner.invoke(app, ["commit"], input="e\ny\n")

    assert result.exit_code == 0, result.output
    assert "! Edit cancelled. The message below is unchanged." in result.output
    assert head_message(git_repo) == "feat: add app"


def test_commit_asks_the_ai_for_plain_text(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    runner.invoke(app, ["commit"], input="n\n")

    assert fake_provider.requests[0].response_schema is None


@pytest.mark.parametrize(
    ("configure", "expected"),
    [
        ([], 1000),
        (["config", "set", "max_output_tokens", "4000", "--global"], 4000),
    ],
    ids=["default", "config-file"],
)
def test_commit_uses_the_configured_output_token_limit(
    git_repo, fake_provider, configure, expected
) -> None:
    """Regression: the limit was fixed at 1000 tokens, so long replies could not fit."""

    if configure:
        assert runner.invoke(app, configure).exit_code == 0
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    runner.invoke(app, ["commit"], input="n\n")

    assert fake_provider.requests[0].max_tokens == expected


def test_commit_output_token_limit_follows_the_environment(
    git_repo, fake_provider, monkeypatch
) -> None:
    monkeypatch.setenv("DIFFSAGE_MAX_OUTPUT_TOKENS", "2500")
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    runner.invoke(app, ["commit"], input="n\n")

    assert fake_provider.requests[0].max_tokens == 2500


def stage_two_large_files(repo: Path) -> None:
    stage_file(repo, "first.py", "# first\n" + "a = 1\n" * 150)
    stage_file(repo, "second.py", "# second\n" + "b = 2\n" * 150)


def test_commit_sends_only_what_fits_the_configured_diff_limit(git_repo, fake_provider) -> None:
    """Regression: the diff limit was fixed at 100,000 characters."""

    assert (
        runner.invoke(app, ["config", "set", "max_diff_characters", "1000", "--global"]).exit_code
        == 0
    )
    stage_two_large_files(git_repo)
    fake_provider.queue("feat: add two files")

    result = runner.invoke(app, ["commit"], input="n\n")

    assert result.exit_code == 0, result.output
    prompt = fake_provider.prompts[0]
    assert "# first" in prompt
    assert "# second" not in prompt
    output = flat(result.output)
    assert "1 file(s) were left out: second.py" in output
    assert "diffsage config set max_diff_characters <characters>" in output
    # The hint is for the user only.
    assert "max_diff_characters" not in prompt


def test_commit_sends_the_whole_diff_under_the_default_limit(git_repo, fake_provider) -> None:
    stage_two_large_files(git_repo)
    fake_provider.queue("feat: add two files")

    result = runner.invoke(app, ["commit"], input="n\n")

    assert "# second" in fake_provider.prompts[0]
    assert "max_diff_characters" not in result.output


@pytest.mark.parametrize("flag", ["--yes", "-y"])
def test_commit_yes_commits_without_asking(git_repo, fake_provider, flag) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit", flag])  # no input: nobody at the keyboard

    assert result.exit_code == 0, result.output
    assert head_message(git_repo) == "feat: add greeting script"
    assert commit_count(git_repo) == 2
    assert "[Y]" not in result.output


def test_commit_dry_run_shows_the_message_and_commits_nothing(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue("feat: add greeting script")

    result = runner.invoke(app, ["commit", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "add greeting script" in result.output
    assert "Dry run: nothing was committed." in result.output
    assert "[Y]" not in result.output
    assert commit_count(git_repo) == 1


def test_commit_rejects_yes_with_dry_run(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")

    result = runner.invoke(app, ["commit", "--yes", "--dry-run"])

    assert result.exit_code == 2
    assert "--yes and --dry-run cannot be used together." in flat(result.output)
    assert fake_provider.requests == []
    assert commit_count(git_repo) == 1


@pytest.mark.parametrize(
    "error",
    [
        # Not retried: the wait asked for is longer than DiffSage is willing to wait.
        RateLimitError("Gemini API rate limit exceeded.", retry_after=3600),
        ProviderError("Gemini API request failed: 500 INTERNAL."),
        InvalidRequestError("Gemini rejected the request: The input token count is too large."),
        ResponseTruncatedError("Gemini's reply was cut off at the output limit of 1000 tokens."),
    ],
)
def test_commit_reports_provider_errors_instead_of_unexpected_error(
    git_repo, fake_provider, error
) -> None:
    """Regression: before the shared handler, AI errors were reported as unexpected errors."""

    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue(error)

    result = runner.invoke(app, ["commit", "--dry-run"])

    assert result.exit_code == ExitCode.AI_PROVIDER
    assert f"✗ {error}" in flat(result.output)
    assert UNEXPECTED_ERROR_MESSAGE not in result.output


def test_commit_recovers_from_a_rate_limit_by_retrying(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue(RateLimitError("Gemini API rate limit exceeded."), "feat: add greeting")

    result = runner.invoke(app, ["commit", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "add greeting" in result.output
    assert len(fake_provider.prompts) == 2
    assert fake_provider.prompts[0] == fake_provider.prompts[1]


def test_truncated_reply_says_how_to_raise_the_limit(git_repo, fake_provider) -> None:
    stage_file(git_repo, "greeting.py", "print('hello')\n")
    fake_provider.queue(ResponseTruncatedError("The reply was cut off at 1000 tokens."))

    result = runner.invoke(app, ["commit", "--dry-run"])

    assert result.exit_code == ExitCode.AI_PROVIDER
    assert "diffsage config set max_output_tokens <tokens>" in flat(result.output)
