from typing import Annotated

import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.wiring import hook_service
from diffsage.exceptions import UsageError
from diffsage.services.hook_service import HOOK_NAMES
from diffsage.ui.hooks_view import HooksView

app = typer.Typer(
    help="Git hooks that bring DiffSage into plain git commit.",
    invoke_without_command=False,
)


@app.command("install")
@handle_command_errors("hooks install")
def install() -> None:
    """Install the prepare-commit-msg and commit-msg hooks in this repository.

    They go where Git runs hooks from, core.hooksPath included. A hook already there is
    kept and still runs first.
    """

    HooksView().show_changes(hook_service().install())


@app.command("uninstall")
@handle_command_errors("hooks uninstall")
def uninstall() -> None:
    """Remove DiffSage's hooks from this repository and put back any hook they kept."""

    HooksView().show_changes(hook_service().uninstall())


@app.command("run", hidden=True)
@handle_command_errors("hooks run")
def run(
    hook: str,
    # What Git passes to the hook: the message file, then for prepare-commit-msg the
    # message's source and commit.
    _arguments: Annotated[list[str] | None, typer.Argument(metavar="[ARGUMENTS]...")] = None,
) -> None:
    """Called by the installed hook scripts, not by people.

    Accepts the hooks and lets the commit go ahead; drafting (prepare-commit-msg) and
    checking (commit-msg) are the next steps of feature/git-hooks.
    """

    if hook not in HOOK_NAMES:
        raise UsageError(f"Unknown hook '{hook}'. DiffSage's hooks are: {', '.join(HOOK_NAMES)}.")
