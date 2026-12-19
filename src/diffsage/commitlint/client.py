"""Reads a repository's commitlint configuration, so a team that uses commitlint keeps one
rule set (branch 12, decided 2026-12-19: commitlint is the established standard).

commitlint configs are mostly JavaScript and take most rules from presets they extend,
so the repository's own commitlint resolves them (`commitlint --print-config json`): the
same code the team's commitlint hook already runs. Without commitlint installed (no
node_modules), JSON configs and package.json are read directly, with the one preset
almost every team uses, @commitlint/config-conventional, built in.
"""

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from diffsage.exceptions import ConfigError
from diffsage.logging.logger import get_logger

logger = get_logger(__name__)

# Where commitlint looks, in its own order (cosmiconfig), at the repository root.
CONFIG_FILES = (
    ".commitlintrc",
    ".commitlintrc.json",
    ".commitlintrc.yaml",
    ".commitlintrc.yml",
    ".commitlintrc.js",
    ".commitlintrc.cjs",
    ".commitlintrc.mjs",
    ".commitlintrc.ts",
    ".commitlintrc.cts",
    ".commitlintrc.mts",
    "commitlint.config.js",
    "commitlint.config.cjs",
    "commitlint.config.mjs",
    "commitlint.config.ts",
    "commitlint.config.cts",
    "commitlint.config.mts",
)

CONFIG_CONVENTIONAL = "@commitlint/config-conventional"

# @commitlint/config-conventional 21's rules, as `commitlint --print-config json` prints
# them. Used only when commitlint is not installed; installed, it answers itself.
CONFIG_CONVENTIONAL_RULES: dict[str, list[Any]] = {
    "body-leading-blank": [1, "always"],
    "body-max-line-length": [2, "always", 100],
    "footer-leading-blank": [1, "always"],
    "footer-max-line-length": [2, "always", 100],
    "header-breaking-change": [2, "never"],
    "header-max-length": [2, "always", 100],
    "header-trim": [2, "always"],
    "subject-case": [2, "never", ["sentence-case", "start-case", "pascal-case", "upper-case"]],
    "subject-empty": [2, "never"],
    "subject-full-stop": [2, "never", "."],
    "type-case": [2, "always", "lower-case"],
    "type-empty": [2, "never"],
    "type-enum": [
        2,
        "always",
        [
            "build",
            "chore",
            "ci",
            "docs",
            "feat",
            "fix",
            "perf",
            "refactor",
            "revert",
            "style",
            "test",
        ],
    ],
}

PRINT_CONFIG_TIMEOUT_SECONDS = 30


def find_config(root: Path) -> Path | None:
    """The repository's commitlint configuration file, or None if it has none."""

    for name in CONFIG_FILES:
        if (root / name).is_file():
            return root / name

    package = root / "package.json"

    if package.is_file() and "commitlint" in _read_json(package, ignore_errors=True):
        return package

    return None


def _read_json(path: Path, *, ignore_errors: bool = False) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        if ignore_errors:
            return {}
        raise ConfigError(f"Cannot read {path.name} as JSON: {error}") from error

    return data if isinstance(data, dict) else {}


class CommitlintClient:
    """Resolves the commitlint rules of the repository at `root`."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def _installed_commitlint(self) -> Path | None:
        binary = self._root / "node_modules" / ".bin" / "commitlint"

        if os.name == "nt":
            binary = binary.with_suffix(".cmd")

        return binary if binary.is_file() else None

    def rules(self, config: Path) -> dict[str, Any]:
        """commitlint's rules for this repository: rule name -> [level, when, value]."""

        commitlint = self._installed_commitlint()

        if commitlint is not None:
            return self._printed_rules(commitlint, config)

        return self._rules_from_file(config)

    def _printed_rules(self, commitlint: Path, config: Path) -> dict[str, Any]:
        try:
            result = subprocess.run(
                [str(commitlint), "--print-config", "json"],
                cwd=self._root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=PRINT_CONFIG_TIMEOUT_SECONDS,
                check=True,
            )
        except subprocess.TimeoutExpired as error:
            raise ConfigError(
                f"commitlint took more than {PRINT_CONFIG_TIMEOUT_SECONDS} seconds to read "
                f"{config.name}."
            ) from error
        except (OSError, subprocess.CalledProcessError) as error:
            output = getattr(error, "stderr", None) or str(error)
            last_line = next(
                (line.strip() for line in reversed(output.splitlines()) if line.strip()), ""
            )
            raise ConfigError(f"commitlint could not read {config.name}: {last_line}") from error

        try:
            printed = json.loads(result.stdout)
        except json.JSONDecodeError as error:
            raise ConfigError(
                f"commitlint printed something other than JSON for {config.name}."
            ) from error

        logger.debug("Read the commitlint rules of %s through commitlint.", config.name)
        rules = printed.get("rules", {}) if isinstance(printed, dict) else {}
        return rules if isinstance(rules, dict) else {}

    def _rules_from_file(self, config: Path) -> dict[str, Any]:
        if config.name == "package.json":
            data = _read_json(config).get("commitlint", {})
        elif config.name in (".commitlintrc", ".commitlintrc.json"):
            data = _read_json(config)
        else:
            raise ConfigError(
                f"DiffSage reads {config.name} through the repository's commitlint, which is "
                "not installed here. Run npm install, then try again."
            )

        if not isinstance(data, dict):
            raise ConfigError(f"The commitlint configuration in {config.name} is not an object.")

        extends = data.get("extends", [])
        presets = [extends] if isinstance(extends, str) else list(extends)
        rules: dict[str, Any] = {}

        for preset in presets:
            if preset != CONFIG_CONVENTIONAL:
                raise ConfigError(
                    f"{config.name} extends '{preset}', which only the repository's commitlint "
                    "can read, and it is not installed here. Run npm install, then try again."
                )
            rules.update(CONFIG_CONVENTIONAL_RULES)

        own = data.get("rules", {})
        rules.update(own if isinstance(own, dict) else {})

        logger.debug("Read the commitlint rules of %s from the file.", config.name)
        return rules
