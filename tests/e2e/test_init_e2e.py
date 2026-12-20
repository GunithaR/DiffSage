"""`diffsage init`: a commented .diffsage.toml that changes nothing until uncommented."""

import re

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.config.commitlint import COMMITLINT_KEYS
from diffsage.config.loader import load_settings
from diffsage.config.policy import load_commit_policy
from diffsage.config.schema import PartialCommitConfig
from diffsage.config.starter import STARTER_RULES, starter_config
from diffsage.exit_codes import ExitCode
from diffsage.models.commit_policy import DEFAULT_COMMIT_POLICY

runner = CliRunner()


def flat(output: str) -> str:
    return " ".join(output.split())


def uncomment_rules(text: str) -> str:
    """What a team gets by removing "# " in front of every rule."""

    return re.sub(r"^# (\w+ = )", r"\1", text, flags=re.MULTILINE)


def test_every_rule_of_the_schema_is_in_the_starter() -> None:
    assert [key for key, _, _ in STARTER_RULES] == list(PartialCommitConfig.model_fields)


def test_init_writes_the_file_at_the_repository_root(git_repo, monkeypatch) -> None:
    subfolder = git_repo / "src" / "shop"
    subfolder.mkdir(parents=True)
    monkeypatch.chdir(subfolder)

    result = runner.invoke(app, ["init"])

    path = git_repo / ".diffsage.toml"
    assert result.exit_code == 0, result.output
    assert "✓ Created" in result.output and ".diffsage.toml" in result.output
    assert "diffsage config show" in flat(result.output)
    assert path.read_bytes() == starter_config().encode()
    assert not (subfolder / ".diffsage.toml").exists()


@pytest.mark.usefixtures("git_repo")
def test_the_starter_changes_nothing_until_uncommented() -> None:
    assert runner.invoke(app, ["init"]).exit_code == 0

    assert load_commit_policy() == DEFAULT_COMMIT_POLICY
    load_settings()


def test_every_rule_can_be_uncommented(git_repo) -> None:
    assert runner.invoke(app, ["init"]).exit_code == 0
    path = git_repo / ".diffsage.toml"
    path.write_text(uncomment_rules(path.read_text()))

    policy = load_commit_policy()

    assert policy.scopes == ("api", "cli", "docs")
    assert policy.max_subject_length == 72
    assert policy.ticket_required is True


def test_an_existing_file_is_never_overwritten(git_repo) -> None:
    path = git_repo / ".diffsage.toml"
    path.write_text('[ai]\nmodel = "team-model"\n')

    result = runner.invoke(app, ["init"])

    assert result.exit_code == ExitCode.USAGE
    assert "already has .diffsage.toml, which DiffSage never overwrites" in flat(result.output)
    assert path.read_text() == '[ai]\nmodel = "team-model"\n'


def test_outside_a_repository() -> None:
    result = runner.invoke(app, ["init"])

    assert result.exit_code == ExitCode.GIT
    assert "Not inside a Git repository. Run diffsage init in the repository" in flat(result.output)


def test_with_commitlint_only_what_commitlint_lacks(git_repo) -> None:
    (git_repo / ".commitlintrc.json").write_text('{"extends": "@commitlint/config-conventional"}')

    result = runner.invoke(app, ["init"])

    path = git_repo / ".diffsage.toml"
    text = path.read_text()
    assert result.exit_code == 0, result.output
    assert "The commit rules come from .commitlintrc.json" in flat(result.output)
    assert "This repository's commit rules come from .commitlintrc.json." in text
    assert not any(f"# {key} = " in text for key in COMMITLINT_KEYS)
    # Uncommented, it still loads: no rule repeats one of commitlint's.
    path.write_text(uncomment_rules(text))
    assert load_commit_policy().ticket_required is True
