from pathlib import Path
from typing import Annotated

import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import load_run_settings
from diffsage.commands.wiring import commit_workflow, hook_service
from diffsage.exceptions import DiffSageError, NoStagedChangesError, UsageError
from diffsage.logging.logger import get_logger
from diffsage.parsers.commit_message_parser import CommitMessageParser
from diffsage.services.hook_service import HOOK_NAMES, add_draft, wants_draft
from diffsage.ui.hooks_view import HooksView

logger = get_logger(__name__)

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


def _prepare_commit_message(message_file: Path, source: str) -> None:
    """prepare-commit-msg: draft the message for a plain `git commit`.

    A failing prepare-commit-msg hook cancels the commit, so a draft that cannot be made
    is a warning, and the editor opens empty as it would without DiffSage.
    """

    if not wants_draft(source):
        logger.info("No draft: Git already has a message (source '%s').", source)
        return

    view = HooksView()

    try:
        settings = load_run_settings({})
        commit_service = commit_workflow(settings).commit_service

        with view.drafting():
            raw_message = commit_service.generate_commit_message(on_notice=view.show_warning)

        draft = CommitMessageParser.parse(raw_message).to_text()

    except NoStagedChangesError:
        # `git commit --allow-empty`: nothing to describe.
        logger.info("No draft: nothing is staged.")
        return

    except DiffSageError as error:
        logger.warning("No draft: %s", error.message)
        view.show_draft_failed(error.message)
        return

    if add_draft(message_file, draft):
        view.show_drafted()
    else:
        logger.info("No draft: the message file already has a message.")


@app.command("run", hidden=True)
@handle_command_errors("hooks run")
def run(
    hook: str,
    # What Git passes to the hook: the message file, then for prepare-commit-msg the
    # message's source and commit.
    arguments: Annotated[list[str] | None, typer.Argument(metavar="[ARGUMENTS]...")] = None,
) -> None:
    """Called by the installed hook scripts, not by people."""

    if hook not in HOOK_NAMES:
        raise UsageError(f"Unknown hook '{hook}'. DiffSage's hooks are: {', '.join(HOOK_NAMES)}.")

    arguments = arguments or []

    if not arguments:
        raise UsageError(f"The {hook} hook needs the commit message file Git passes it.")

    if hook == "prepare-commit-msg":
        source = arguments[1] if len(arguments) > 1 else ""
        _prepare_commit_message(Path(arguments[0]), source)

    # commit-msg: checking the message is the next step of feature/git-hooks.
