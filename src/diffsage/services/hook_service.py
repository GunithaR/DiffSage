"""Install and remove DiffSage's Git hooks (`diffsage hooks install` / `uninstall`).

Each hook is a small POSIX shell script that hands over to `diffsage hooks run <hook>`.
Git for Windows runs hooks with its own sh, so the same script works on every system.
"""

import shlex
from pathlib import Path

from diffsage.exceptions import HookConflictError, NotGitRepositoryError
from diffsage.git.client import GitClient
from diffsage.logging.logger import get_logger
from diffsage.models.hooks import HookAction, HookChange
from diffsage.parsers.commit_message_parser import has_message_text

logger = get_logger(__name__)

HOOK_NAMES = ("prepare-commit-msg", "commit-msg")

# How DiffSage recognises its own hook, so it never overwrites or deletes anyone else's.
HOOK_MARKER = "# Installed by DiffSage"

# A hook that was already there is renamed to this and run first by DiffSage's hook.
KEPT_HOOK_SUFFIX = ".pre-diffsage"

_HOOK_TEMPLATE = """\
#!/bin/sh
{marker}: diffsage hooks install. Remove it with: diffsage hooks uninstall

# The {name} hook that was here before DiffSage, if any, runs first, as before.
kept_hook="$(dirname "$0")/{kept_name}"
if [ -x "$kept_hook" ]; then
    "$kept_hook" "$@" || exit $?
fi

# The Python that installed this hook, then diffsage on PATH. Without either, the
# commit goes ahead as if DiffSage were not here.
python={python}
if [ -x "$python" ]; then
    exec "$python" -m diffsage hooks run {name} "$@"
elif command -v diffsage >/dev/null 2>&1; then
    exec diffsage hooks run {name} "$@"
fi
exit 0
"""


def hook_script(name: str, python_executable: str) -> str:
    """The text of DiffSage's hook `name`, calling DiffSage through `python_executable`."""

    return _HOOK_TEMPLATE.format(
        marker=HOOK_MARKER,
        name=name,
        kept_name=name + KEPT_HOOK_SUFFIX,
        # Forward slashes: Git for Windows' sh reads C:/... but not C:\... paths.
        python=shlex.quote(Path(python_executable).as_posix()),
    )


def wants_draft(source: str) -> bool:
    """Whether prepare-commit-msg should draft a message, from the source Git passes it.

    Git passes no source only for a plain `git commit`. Every other source already has a
    message that is not DiffSage's to replace: "message" (-m, -F, --fixup), "template"
    (-t, commit.template), "merge", "squash", and "commit" (--amend, -c, -C, revert).
    """

    return not source


# Shown in the editor under the draft. Saving, or closing without saving, commits the
# draft, because DiffSage already wrote it to the file: an empty message is Git's only
# way to cancel, so the editor says so.
DRAFT_MARKER = "# DiffSage drafted the message above"
CANCEL_HINT = (
    f"{DRAFT_MARKER}: keep it, change it, or delete it to cancel\n"
    "# the commit (Git cancels a commit whose message is empty).\n"
)


def was_drafted(message_text: str) -> bool:
    """Whether this message file went through DiffSage's draft (its hint is still there)."""

    return any(line.startswith(DRAFT_MARKER) for line in message_text.splitlines())


def add_draft(message_file: Path, draft: str, hint: str | None = None) -> bool:
    """Put `draft` (and `hint`, if any) at the top of Git's message file, above Git's
    comment lines.

    Returns False, changing nothing, when the file already holds a message, for example
    one written by the hook DiffSage kept, which runs first.
    """

    existing = message_file.read_text(encoding="utf-8", errors="replace")

    if has_message_text(existing):
        return False

    # Git's file starts with a blank line, then its "# Please enter..." comments.
    message_file.write_text(
        draft + "\n" + "\n" + (hint or "") + existing.lstrip("\n"),
        encoding="utf-8",
        newline="\n",
    )
    return True


def _is_diffsage_hook(path: Path) -> bool:
    try:
        return HOOK_MARKER in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def _kept_path(path: Path) -> Path:
    return path.with_name(path.name + KEPT_HOOK_SUFFIX)


class HookService:
    def __init__(self, git_client: GitClient, python_executable: str) -> None:
        self._git_client = git_client
        self._python_executable = python_executable

    def _hooks_directory(self) -> Path:
        if not self._git_client.is_git_repository():
            raise NotGitRepositoryError(
                "Not inside a Git repository. Run diffsage hooks in the repository whose "
                "commits it should help with."
            )

        return self._git_client.hooks_directory()

    def cancel_hint(self) -> str | None:
        """CANCEL_HINT, or None when Git would keep it as message text.

        Git removes only lines starting with its comment character, "#" unless
        core.commentChar (or core.commentString) says otherwise.
        """

        for key in ("core.commentString", "core.commentChar"):
            value = self._git_client.config_value(key)

            if value is not None and value != "#":
                return None

        return CANCEL_HINT

    def install(self) -> list[HookChange]:
        """Write DiffSage's hooks, keeping any other hook already there."""

        directory = self._hooks_directory()
        paths = [directory / name for name in HOOK_NAMES]

        # Checked for every hook before any is written, so a conflict changes nothing.
        for path in paths:
            if path.exists() and not _is_diffsage_hook(path) and _kept_path(path).exists():
                raise HookConflictError(
                    f"Cannot install the {path.name} hook: {path} is not DiffSage's, and "
                    f"{_kept_path(path).name} already exists beside it, so there is nowhere "
                    "to keep it. Move one of the two files away, then run diffsage hooks "
                    "install again."
                )

        directory.mkdir(parents=True, exist_ok=True)

        return [self._install_hook(path) for path in paths]

    def _install_hook(self, path: Path) -> HookChange:
        script = hook_script(path.name, self._python_executable)

        if not path.exists():
            action = HookAction.INSTALLED
        elif _is_diffsage_hook(path):
            if path.read_text(encoding="utf-8", errors="replace") == script:
                return HookChange(path.name, path, HookAction.UNCHANGED)

            action = HookAction.UPDATED
        else:
            path.rename(_kept_path(path))
            action = HookAction.KEPT_EXISTING

        # "\n" line endings on every system: with "\r\n", sh cannot read the #! line.
        path.write_text(script, encoding="utf-8", newline="\n")
        path.chmod(0o755)

        logger.info("Hook %s %s.", path.name, action)

        return HookChange(path.name, path, action)

    def uninstall(self) -> list[HookChange]:
        """Remove DiffSage's hooks and put back any hook they had kept."""

        directory = self._hooks_directory()

        return [self._uninstall_hook(directory / name) for name in HOOK_NAMES]

    def _uninstall_hook(self, path: Path) -> HookChange:
        kept = _kept_path(path)
        removed = False

        if path.exists():
            if not _is_diffsage_hook(path):
                return HookChange(path.name, path, HookAction.LEFT_ALONE)

            path.unlink()
            removed = True

        if kept.exists():
            # Also when DiffSage's hook was deleted by hand: the kept hook is the user's.
            kept.rename(path)
            action = HookAction.RESTORED
        elif removed:
            action = HookAction.REMOVED
        else:
            return HookChange(path.name, path, HookAction.NOT_INSTALLED)

        logger.info("Hook %s %s.", path.name, action)

        return HookChange(path.name, path, action)
