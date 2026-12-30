"""What a release needs to run, read from the project's own files as they are in Git."""

import json
import re
import tomllib
from collections.abc import Callable
from typing import Any

from diffsage.git.client import GitClient
from diffsage.logging.logger import get_logger

logger = get_logger(__name__)

# (what is required, file at the repository root, how to read it, where it says so)
_SOURCES: tuple[tuple[str, str, Callable[[str], Any], tuple[str, str]], ...] = (
    ("Python", "pyproject.toml", tomllib.loads, ("project", "requires-python")),
    ("Node.js", "package.json", json.loads, ("engines", "node")),
)
_VERSION = r"\d+(?:\.\d+)*"
_AT_LEAST = re.compile(rf"^>=\s*(?P<lower>{_VERSION})(?:\s*,?\s*<\s*(?P<upper>{_VERSION}))?$")


def _in_words(name: str, versions: str) -> str:
    """ ">=3.12" is "Python 3.12 or newer"; anything less usual is shown as written."""

    match = _AT_LEAST.match(versions)

    if match is None:
        return f"{name} {versions}"

    before = f", before {match['upper']}" if match["upper"] else ""
    return f"{name} {match['lower']} or newer{before}"


def _required_versions(
    git_client: GitClient, ref: str, path: str, load: Callable[[str], Any], keys: tuple[str, str]
) -> str | None:
    text = git_client.read_file(ref, path)

    if text is None:
        return None

    try:
        value = load(text)
    except ValueError:  # TOMLDecodeError and JSONDecodeError are both ValueErrors.
        logger.debug("Compatibility: %s at %s could not be read.", path, ref)
        return None

    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None

    return value.strip() or None if isinstance(value, str) else None


def requirements(git_client: GitClient, revision_range: str) -> tuple[str, ...]:
    """One sentence per requirement of the newer release, saying so when it changed."""

    # An empty side means HEAD, as for Git.
    old, new = (ref or "HEAD" for ref in re.split(r"\.{2,3}", revision_range, maxsplit=1))
    sentences = []

    for name, path, load, keys in _SOURCES:
        now = _required_versions(git_client, new, path, load, keys)

        if now is None:
            continue

        before = _required_versions(git_client, old, path, load, keys)
        changed = f" (previously {_in_words(name, before)})" if before and before != now else ""
        sentences.append(f"Requires {_in_words(name, now)}{changed}.")

    return tuple(sentences)
