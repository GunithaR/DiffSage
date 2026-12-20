"""`diffsage config show`: every setting and commit rule, and where each one came from."""

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.config.paths import display_path, get_global_config_path
from diffsage.config.resolver import setting_origins
from diffsage.exit_codes import ExitCode

runner = CliRunner()


def rows(output: str) -> dict[str, tuple[str, str]]:
    """Setting -> (value, from), read from the printed tables."""

    found = {}

    for line in output.splitlines():
        cells = [cell for cell in line.strip("│ ").split("  ") if cell.strip()]
        if len(cells) >= 3 and cells[0].strip() not in ("Setting",):
            found[cells[0].strip()] = (cells[1].strip(), cells[-1].strip())

    return found


@pytest.fixture(autouse=True)
def wide_terminal(monkeypatch) -> None:
    """Temporary paths are long; on a narrow terminal they wrap onto a second line."""

    monkeypatch.setenv("COLUMNS", "400")


@pytest.fixture
def global_file():
    path = get_global_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@pytest.mark.usefixtures("git_repo")
def test_with_nothing_configured_everything_is_a_default() -> None:
    result = runner.invoke(app, ["config", "show"])

    assert result.exit_code == 0, result.output
    shown = rows(result.output)
    assert shown["model"] == ("gemini-3.5-flash-lite", "default")
    assert shown["max_subject_length"] == ("none", "default")
    assert shown["scopes"] == ("any", "default")
    assert "commitlint rules" not in result.output


def test_each_value_names_the_place_that_set_it(git_repo, global_file, monkeypatch) -> None:
    global_file.write_text(
        "[ai]\nmax_output_tokens = 2000\n\n"
        "[commit]\nbody_required = true\nbreaking_needs_footer = true\n"
    )
    (git_repo / ".diffsage.toml").write_text(
        '[ai]\nmodel = "gemini-2.5-pro"\n\n[commit]\nticket_pattern = "SHOP-[0-9]+"\n'
    )
    (git_repo / ".commitlintrc.json").write_text(
        '{"extends": "@commitlint/config-conventional",'
        ' "rules": {"scope-enum": [2, "always", ["cart", "api"]]}}'
    )
    monkeypatch.setenv("DIFFSAGE_TIMEOUT", "90")

    result = runner.invoke(app, ["config", "show", "--max-retries", "5"])

    assert result.exit_code == 0, result.output
    shown = rows(result.output)
    assert shown["max_output_tokens"] == ("2000", display_path(global_file))
    assert shown["model"] == ("gemini-2.5-pro", ".diffsage.toml")
    assert shown["timeout"] == ("90", "DIFFSAGE_TIMEOUT")
    assert shown["max_retries"] == ("5", "--max-retries")
    assert shown["scopes"] == ("cart, api", ".commitlintrc.json (scope-enum)")
    assert shown["max_subject_length"] == ("100", ".commitlintrc.json (header-max-length)")
    assert shown["ticket_pattern"] == ("SHOP-[0-9]+", ".diffsage.toml")
    # With commitlint, its five rules come from commitlint alone; the others still layer.
    assert shown["body_required"] == ("false", "default")
    assert shown["breaking_needs_footer"] == ("true", display_path(global_file))
    assert "commitlint rules DiffSage does not apply (commitlint still does): " in " ".join(
        result.output.split()
    )
    assert "subject-case" in result.output


def test_the_repository_file_wins_over_the_global_file(git_repo, global_file) -> None:
    global_file.write_text('[ai]\nmodel = "personal-model"\n\n[commit]\nmax_subject_length = 50\n')
    (git_repo / ".diffsage.toml").write_text(
        '[ai]\nmodel = "team-model"\n\n[commit]\nmax_subject_length = 72\n'
    )

    shown = rows(runner.invoke(app, ["config", "show"]).output)

    assert shown["model"] == ("team-model", ".diffsage.toml")
    assert shown["max_subject_length"] == ("72", ".diffsage.toml")


def test_outside_a_repository(global_file) -> None:
    global_file.write_text("[network]\ntimeout = 45\n")

    shown = rows(runner.invoke(app, ["config", "show"]).output)

    assert shown["timeout"] == ("45", display_path(global_file))


def test_an_invalid_configuration_is_an_error(git_repo) -> None:
    (git_repo / ".diffsage.toml").write_text('[commit]\nticket_pattern = "SHOP-[0-9"\n')

    result = runner.invoke(app, ["config", "show"])

    assert result.exit_code == ExitCode.CONFIGURATION
    assert "ticket_pattern" in result.output


def test_origins_follow_the_order_settings_are_resolved_in(git_repo, monkeypatch) -> None:
    (git_repo / ".diffsage.toml").write_text("[network]\ntimeout = 60\n")
    monkeypatch.setenv("DIFFSAGE_TIMEOUT", "90")

    assert setting_origins()["timeout"] == "DIFFSAGE_TIMEOUT"
    assert setting_origins({"--timeout": 5})["timeout"] == "--timeout"
