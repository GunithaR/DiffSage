from importlib.metadata import version

import pytest
from typer.testing import CliRunner

from diffsage.cli import app

runner = CliRunner()


@pytest.mark.parametrize("flag", ["--version", "-v", "-V"])
def test_version_flags(flag) -> None:
    """--version, -v as in `git -v`, and -V as in `pip -V` / `python -V`."""

    result = runner.invoke(app, [flag])

    assert result.exit_code == 0
    assert result.stdout.strip() == version("diffsage")


def test_short_v_on_a_command_is_not_the_version() -> None:
    """Like `git commit -v`, -v after a command is reserved for --verbose."""

    result = runner.invoke(app, ["commit", "-v"])

    assert result.stdout.strip() != version("diffsage")
