"""`diffsage commit` never commits a message that breaks the repository's rules."""

from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()


def flat(output: str) -> str:
    return " ".join(output.split())


def team_repo(git_repo) -> None:
    (git_repo / ".diffsage.toml").write_text('[commit]\nscopes = ["cart", "api"]\n')
    (git_repo / "cart.py").write_text("cart\n")
    run_git(["add", "cart.py"], git_repo)


def head(git_repo) -> str:
    return run_git(["rev-parse", "HEAD"], git_repo).stdout


def test_yes_refuses_a_message_that_breaks_the_rules(git_repo, fake_provider) -> None:
    team_repo(git_repo)
    before = head(git_repo)
    fake_provider.queue("fix(ui): round totals", "fix(ui): round totals again")

    result = runner.invoke(app, ["commit", "--yes"])

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert (
        "Nothing was committed: the message breaks the repository rules. 'ui' is not an "
        "allowed scope. Use one of: cart, api. (rules from .diffsage.toml)"
    ) in flat(result.output)
    assert head(git_repo) == before
    # The rules reached the AI, and it was asked once more.
    assert "Use only these scopes: cart, api." in fake_provider.prompts[0]
    assert len(fake_provider.prompts) == 2


def test_yes_commits_a_draft_fixed_on_the_second_try(git_repo, fake_provider) -> None:
    team_repo(git_repo)
    fake_provider.queue("fix(ui): round totals", "fix(cart): round totals")

    result = runner.invoke(app, ["commit", "--yes"])

    assert result.exit_code == 0, result.output
    assert run_git(["log", "-1", "--format=%s"], git_repo).stdout.strip() == (
        "fix(cart): round totals"
    )


def test_y_shows_why_and_asks_again(git_repo, fake_provider) -> None:
    team_repo(git_repo)
    before = head(git_repo)
    fake_provider.queue("fix(ui): a", "fix(ui): b")

    result = runner.invoke(app, ["commit"], input="y\nn\n")

    assert result.exit_code == 0, result.output
    assert "Not committed: the message breaks the repository rules." in flat(result.output)
    assert "Press E to edit it, or R for a new suggestion." in flat(result.output)
    assert head(git_repo) == before
