"""Runs DiffSage's own commit check inside the browser (see site.js).

Nothing is copied or rewritten here: the rules file and the message go through the same
functions as `diffsage commit --check`. Only the question "where is the repository?" is
answered for DiffSage, because a browser has no Git to ask.
"""

import json
from pathlib import Path

from diffsage.config import policy
from diffsage.exceptions import DiffSageError
from diffsage.parsers.commit_message_parser import check_commit_message


def use_folder(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    policy.find_repository_root = lambda: folder
    policy.get_local_config_path = lambda: folder / ".diffsage.toml"
    policy.get_global_config_path = lambda: folder / "no-personal-rules.toml"


def check(message: str, rules: str) -> str:
    """The result as JSON: whether it passes, DiffSage's words and its exit code."""

    policy.get_local_config_path().write_text(rules, encoding="utf-8")

    try:
        result = check_commit_message(message, policy.load_commit_policy())
    except DiffSageError as error:
        return json.dumps({"ok": False, "text": error.message, "code": int(error.exit_code)})

    text = "The message follows the rules."

    if result.skipped:
        text = f"Accepted without checking: {result.skipped}."

    return json.dumps({"ok": True, "text": text, "code": 0})
