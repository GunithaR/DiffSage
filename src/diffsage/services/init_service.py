from dataclasses import dataclass
from pathlib import Path

from diffsage.commitlint.client import find_config
from diffsage.config.starter import starter_config
from diffsage.exceptions import NotGitRepositoryError, UsageError

STARTER_FILE_NAME = ".diffsage.toml"


@dataclass(frozen=True, slots=True)
class StarterFile:
    path: Path
    # The repository's commitlint file, when its rules come from there.
    commitlint_config: str | None


def write_starter_file(root: Path | None) -> StarterFile:
    """Write the commented .diffsage.toml at the repository root; never over a file."""

    if root is None:
        raise NotGitRepositoryError(
            "Not inside a Git repository. Run diffsage init in the repository the rules are for."
        )

    path = root / STARTER_FILE_NAME
    commitlint = find_config(root)
    commitlint_name = commitlint.name if commitlint is not None else None

    try:
        # "x": fails if the file exists, with no gap between checking and writing.
        with path.open("x", encoding="utf-8", newline="\n") as file:
            file.write(starter_config(commitlint_name))
    except FileExistsError as error:
        raise UsageError(
            f"This repository already has {STARTER_FILE_NAME}, which DiffSage never "
            "overwrites. Edit it instead; diffsage config show shows what is in effect."
        ) from error

    return StarterFile(path, commitlint_name)
