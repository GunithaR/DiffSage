import os
from pathlib import Path
from typing import Annotated

import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import load_run_settings
from diffsage.commands.wiring import commit_workflow, hook_service
from diffsage.config.draft import draft_switch
from diffsage.config.paths import get_log_file_path
from diffsage.config.policy import load_commit_policy
from diffsage.exceptions import (
    CommitMessageCheckError,
    DiffSageError,
    NoStagedChangesError,
    UsageError,
)
from diffsage.logging.logger import get_logger
from diffsage.parsers.commit_message_parser import (
    CommitMessageParser,
    check_commit_message,
    has_message_text,
)
from diffsage.services.hook_service import (
    HOOK_NAMES,
    add_draft,
    has_message,
    message_source,
    wants_draft,
    was_drafted,
)
from diffsage.ui.commit_view import CommitView
from diffsage.ui.hooks_view import HooksView

logger = get_logger(__name__)

app = typer.Typer(
    help="Git hooks that bring DiffSage into plain git commit.",
    invoke_without_command=False,
)


@app.command("install")
@handle_command_errors("hooks install")
def install(
    check_only: bool = typer.Option(
        False,
        "--check-only",
        help="Install only the commit-msg check: no AI drafts, no API key needed.",
    ),
) -> None:
    """Install the prepare-commit-msg and commit-msg hooks in this repository.

    They go where Git runs hooks from, core.hooksPath included. A hook already there is
    kept and still runs first.
    """

    HooksView().show_changes(hook_service().install(check_only=check_only))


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

    switch = draft_switch()

    if not switch.enabled:
        # Turned off on purpose: the editor opens as without DiffSage, with no message.
        logger.info("No draft: turned off by %s.", switch.source)
        return

    if has_message(message_file):
        # Before the AI is asked: a draft would only be thrown away.
        logger.info("No draft: the message file already has a message.")
        return

    view = HooksView()
    # The same spinner as `diffsage commit`. The message panel comes after the editor, from
    # commit-msg: what is committed is what the person left there, not this draft.
    commit_view = CommitView()

    try:
        settings = load_run_settings({})
        policy = load_commit_policy()
        commit_service = commit_workflow(settings, policy).commit_service

        with commit_view.generating():
            raw_message = commit_service.generate_commit_message(on_notice=view.show_warning)

        commit_message = CommitMessageParser.parse(raw_message, policy)

    except NoStagedChangesError:
        # `git commit --allow-empty`: nothing to describe.
        logger.info("No draft: nothing is staged.")
        return

    except DiffSageError as error:
        logger.warning("No draft: %s", error.message)
        view.show_draft_failed(error.message)
        return

    service = hook_service()

    if add_draft(message_file, commit_message.to_text(), service.cancel_hint()):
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
    """Called by the installed hook scripts and hook managers, not by people.

    Only a message that breaks the rules stops the commit (exit code 9). Any other
    failure is DiffSage's own problem, not the commit's: it is shown as a warning and
    the commit goes ahead.
    """

    try:
        _run_hook(hook, arguments or [])

    except CommitMessageCheckError:
        raise

    except DiffSageError as error:
        logger.warning("%s hook failed: %s", hook, error.message)
        HooksView().show_hook_failed(hook, error.message)

    # The one other place a broad except is right (docs/conventions.md, Errors): a bug in
    # DiffSage must not stop people committing.
    except Exception:
        logger.exception("Unexpected error in the %s hook.", hook)
        HooksView().show_hook_failed(
            hook, f"an unexpected error; details are in {get_log_file_path()}."
        )


def _run_hook(hook: str, arguments: list[str]) -> None:
    if hook not in HOOK_NAMES:
        raise UsageError(f"Unknown hook '{hook}'. DiffSage's hooks are: {', '.join(HOOK_NAMES)}.")

    if not arguments:
        raise UsageError(f"The {hook} hook needs the commit message file Git passes it.")

    if hook == "prepare-commit-msg":
        _prepare_commit_message(Path(arguments[0]), message_source(arguments, os.environ))
    else:
        _check_commit_message(arguments[0])


def _check_commit_message(message_file: str) -> None:
    """commit-msg: reject a message that breaks the rules, with the reason.

    The same check as `diffsage commit --check`, so both apply one rule set. It fails
    with exit code 9, which makes Git cancel the commit; Git itself prints nothing more,
    so the message says what to do next.
    """

    try:
        text = Path(message_file).read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise UsageError(
            f"Cannot read the commit message file '{message_file}': {error.strerror}."
        ) from error

    if not has_message_text(text):
        # Git runs commit-msg before its own empty-message check: leave that to Git, which
        # aborts with its usual message, or commits with --allow-empty-message.
        logger.info("Empty commit message: left to Git.")
        return

    try:
        result = check_commit_message(text, load_commit_policy())
    except CommitMessageCheckError as error:
        logger.info("Commit message rejected: %s", error.message)
        raise CommitMessageCheckError(
            f"Commit cancelled: the message does not follow Conventional Commits. "
            f"{error.message} Your message is kept: fix it with "
            f"git commit -e -F {message_file}"
        ) from error

    logger.info("Commit message accepted%s.", f" ({result.skipped})" if result.skipped else "")

    # Only after DiffSage's editor flow (its hint is still in the file): a message typed
    # with -m is already on screen.
    if result.message is not None and was_drafted(text):
        HooksView().show_accepted()
        CommitView().show_commit(result.message)
