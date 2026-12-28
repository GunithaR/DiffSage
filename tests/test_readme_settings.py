"""README's settings table matches the code: every setting, its config file location,
environment variable, flag, default and allowed values."""

import re
from pathlib import Path

import pytest

from diffsage.config import schema
from diffsage.config.defaults import DEFAULT_CONFIG
from diffsage.config.resolver import COMMAND_LINE_OPTIONS, ENVIRONMENT_VARIABLES
from diffsage.config.schema import CONFIG_KEYS

README = Path(__file__).parent.parent / "README.md"

RANGES = {
    "max_output_tokens": (schema.MIN_OUTPUT_TOKENS, schema.MAX_OUTPUT_TOKENS),
    "max_diff_characters": (schema.MIN_DIFF_CHARACTERS, schema.MAX_DIFF_CHARACTERS),
    "timeout": (schema.MIN_TIMEOUT_SECONDS, schema.MAX_TIMEOUT_SECONDS),
    "max_retries": (schema.MIN_RETRIES, schema.MAX_RETRIES),
}


def settings_table() -> dict[str, list[str]]:
    text = README.read_text(encoding="utf-8")
    table = text.split("| Setting | Config file |", 1)[1].split("\n\n", 1)[0]
    rows = {}

    for line in table.splitlines()[2:]:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        rows[cells[0].strip("`")] = cells

    return rows


def test_the_table_lists_every_setting_once() -> None:
    assert list(settings_table()) == list(CONFIG_KEYS)


@pytest.mark.parametrize("key", list(CONFIG_KEYS))
def test_each_row_matches_the_code(key) -> None:
    _setting, config_file, variable, flag, default, allowed = settings_table()[key]
    section, option = CONFIG_KEYS[key]

    assert config_file == f"`[{section}] {option}`"

    variables = [
        name for name, place in ENVIRONMENT_VARIABLES.items() if place == (section, option)
    ]
    assert variable == f"`{variables[0]}`"

    flags = [name for name, place in COMMAND_LINE_OPTIONS.items() if place == (section, option)]
    assert flag == (f"`{flags[0]}`" if flags else "")

    expected_default = getattr(getattr(DEFAULT_CONFIG, section), option)

    if expected_default is None:
        assert default == "none"
    else:
        assert re.match(rf"`{re.escape(str(expected_default))}`", default), default

    if key in RANGES:
        low, high = RANGES[key]
        assert allowed == f"{low}–{high}"
