"""A team's [commit] rules in the repository's .diffsage.toml, applied by
`diffsage commit --check` and by the commit-msg hook in a real `git commit`."""

import os
import subprocess

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.config.paths import get_global_config_path
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()

RULES = """\
[commit]
types = ["feat", "fix", "docs"]
scopes = ["cart", "api"]
max_subject_length = 50
ticket_pattern = "SHOP-[0-9]+"
ticket_required = true
"""


def flat(output: str) -> str:
    return " ".join(output.split())


@pytest.fixture
def team_repo(git_repo):
    (git_repo / ".diffsage.toml").write_text(RULES)
    return git_repo


def check(text: str):
    return runner.invoke(app, ["commit", "--check", "-"], input=text)


@pytest.mark.usefixtures("team_repo")
def test_check_applies_the_repository_rules() -> None:
    accepted = check("fix(cart): round totals SHOP-42\n")
    rejected = check("chore(ui): tidy up the whole checkout page layout for mobile\n")
    no_ticket = check("fix(cart): round totals\n")

    assert accepted.exit_code == 0, accepted.output
    assert rejected.exit_code == ExitCode.CHECK_FAILED
    assert "'chore' is not an allowed commit type. Use one of: feat, fix, docs." in flat(
        rejected.output
    )
    assert no_ticket.exit_code == ExitCode.CHECK_FAILED
    assert "Mention the ticket, matching 'SHOP-[0-9]+'. (rules from .diffsage.toml)" in flat(
        no_ticket.output
    )


@pytest.mark.usefixtures("team_repo")
def test_a_personal_global_file_cannot_loosen_the_team_rules() -> None:
    global_file = get_global_config_path()
    global_file.parent.mkdir(parents=True, exist_ok=True)
    global_file.write_text("[commit]\nmax_subject_length = 200\nticket_required = false\n")

    result = check("fix(cart): round every total in the cart to two decimal places\n")

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert "the limit is 50." in flat(result.output)
    assert "Mention the ticket" in flat(result.output)


def test_rules_outside_a_repository_come_from_the_global_file() -> None:
    global_file = get_global_config_path()
    global_file.parent.mkdir(parents=True, exist_ok=True)
    global_file.write_text("[commit]\nscope_required = true\n")

    result = check("fix: round totals\n")

    assert result.exit_code == ExitCode.CHECK_FAILED
    assert "A scope is required" in flat(result.output)


def test_invalid_rules_are_a_configuration_error(git_repo) -> None:
    (git_repo / ".diffsage.toml").write_text('[commit]\nticket_pattern = "SHOP-[0-9"\n')

    result = check("fix: round totals\n")

    assert result.exit_code == ExitCode.CONFIGURATION
    assert "commit.ticket_pattern: 'SHOP-[0-9' is not a valid regular expression" in flat(
        result.output
    )


@pytest.mark.skipif(os.name == "nt", reason="hook scripts need a POSIX shell")
@pytest.mark.usefixtures("separate_home")
def test_the_commit_msg_hook_applies_the_rules_in_a_real_commit(team_repo) -> None:
    assert runner.invoke(app, ["hooks", "install"]).exit_code == 0
    (team_repo / "cart.py").write_text("cart\n")
    run_git(["add", "cart.py"], team_repo)

    def commit(message: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "commit", "-m", message],
            cwd=team_repo,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    rejected = commit("fix(ui): round totals")
    accepted = commit("fix(cart): round totals SHOP-42")

    assert rejected.returncode != 0
    assert "'ui' is not an allowed scope. Use one of: cart, api." in flat(rejected.stderr)
    assert "Mention the ticket" in flat(rejected.stderr)
    assert accepted.returncode == 0, accepted.stderr
