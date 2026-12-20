import json
import os
from pathlib import Path

import pytest

from diffsage.commitlint.client import (
    CONFIG_CONVENTIONAL_RULES,
    CommitlintClient,
    find_config,
)
from diffsage.exceptions import ConfigError

posix_only = pytest.mark.skipif(os.name == "nt", reason="the fake commitlint is a sh script")


def test_no_config(tmp_path) -> None:
    (tmp_path / "package.json").write_text('{"name": "shop"}')

    assert find_config(tmp_path) is None


def test_configs_are_found_in_commitlint_s_order(tmp_path) -> None:
    (tmp_path / "commitlint.config.js").write_text("module.exports = {}")
    (tmp_path / ".commitlintrc.json").write_text("{}")

    assert find_config(tmp_path) == tmp_path / ".commitlintrc.json"


def test_package_json_with_a_commitlint_key(tmp_path) -> None:
    (tmp_path / "package.json").write_text('{"commitlint": {"rules": {}}}')

    assert find_config(tmp_path) == tmp_path / "package.json"


def test_json_config_with_config_conventional(tmp_path) -> None:
    config = tmp_path / ".commitlintrc.json"
    config.write_text(
        json.dumps(
            {
                "extends": ["@commitlint/config-conventional"],
                "rules": {"header-max-length": [2, "always", 72]},
            }
        )
    )

    rules = CommitlintClient(tmp_path).rules(config)

    assert rules["type-enum"] == CONFIG_CONVENTIONAL_RULES["type-enum"]
    assert rules["header-max-length"] == [2, "always", 72]


def test_package_json_config(tmp_path) -> None:
    config = tmp_path / "package.json"
    config.write_text('{"commitlint": {"rules": {"scope-empty": [2, "never"]}}}')

    assert CommitlintClient(tmp_path).rules(config) == {"scope-empty": [2, "never"]}


@pytest.mark.parametrize(
    ("name", "content", "problem"),
    [
        ("commitlint.config.js", "module.exports = {}", "Run npm install"),
        (".commitlintrc.yaml", "rules: {}", "Run npm install"),
        (
            ".commitlintrc.json",
            '{"extends": ["@acme/commitlint-config"]}',
            "extends '@acme/commitlint-config', which only the repository's commitlint",
        ),
        (".commitlintrc", "rules: {}", "Cannot read .commitlintrc as JSON"),
    ],
)
def test_what_needs_commitlint_installed(tmp_path, name, content, problem) -> None:
    config = tmp_path / name
    config.write_text(content)

    with pytest.raises(ConfigError, match=problem.replace("(", r"\(").replace(")", r"\)")):
        CommitlintClient(tmp_path).rules(config)


def fake_commitlint(root: Path, script: str) -> None:
    binary = root / "node_modules" / ".bin" / "commitlint"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n" + script)
    binary.chmod(0o755)


@posix_only
def test_installed_commitlint_resolves_the_rules(tmp_path) -> None:
    printed = {"extends": ["@acme/config"], "rules": {"type-enum": [2, "always", ["feat"]]}}
    fake_commitlint(
        tmp_path,
        f'[ "$*" = "--print-config json" ] || exit 1\necho \'{json.dumps(printed)}\'\n',
    )
    config = tmp_path / "commitlint.config.ts"
    config.write_text("export default {}")

    assert CommitlintClient(tmp_path).rules(config) == {"type-enum": [2, "always", ["feat"]]}


@posix_only
@pytest.mark.parametrize(
    ("script", "problem"),
    [
        (
            "echo 'Error: Cannot find module @acme/config' >&2\nexit 1\n",
            "commitlint could not read commitlint.config.js: Error: Cannot find module",
        ),
        ("echo 'not json'\n", "commitlint printed something other than JSON"),
    ],
)
def test_commitlint_failures_are_configuration_errors(tmp_path, script, problem) -> None:
    fake_commitlint(tmp_path, script)
    config = tmp_path / "commitlint.config.js"
    config.write_text("module.exports = {}")

    with pytest.raises(ConfigError, match=problem):
        CommitlintClient(tmp_path).rules(config)
