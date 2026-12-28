import sys
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import (
    BaseUrlOverride,
    DryRunOption,
    JsonOption,
    MaxRetriesOverride,
    ModelOverride,
    ProfileOverride,
    ProviderOverride,
    TimeoutOverride,
    VerboseOption,
    YesOption,
    check_yes_and_dry_run,
    command_line_overrides,
    load_run_settings,
)
from diffsage.commands.wiring import commit_workflow
from diffsage.config.policy import load_commit_policy
from diffsage.exceptions import CommitMessageCheckError, InvalidCommitMessageError, UsageError
from diffsage.git.client import GitClient
from diffsage.logging.logger import get_logger
from diffsage.models.commit_message import CommitMessage
from diffsage.models.commit_policy import CommitPolicy
from diffsage.parsers.commit_message_parser import CommitMessageParser, check_commit_message
from diffsage.services.commit_service import CommitService
from diffsage.ui.commit_view import CommitView
from diffsage.ui.json_output import emit

logger = get_logger(__name__)


def generate_message(
    commit_service: CommitService,
    on_attempt: Callable[[int, int], None] | None = None,
    on_notice: Callable[[str], None] | None = None,
) -> str:
    return commit_service.generate_commit_message(
        on_attempt=on_attempt,
        on_notice=on_notice,
    )


def _broken_rules(commit_message: CommitMessage, policy: CommitPolicy) -> str | None:
    """What the message breaks of the repository's rules: the same check as the
    commit-msg hook, so DiffSage never commits a message the hook or CI would reject."""

    try:
        check_commit_message(commit_message.to_text(), policy)
    except CommitMessageCheckError as error:
        return error.message

    return None


def _create_commit(git_client: GitClient, view: CommitView, commit_message: CommitMessage) -> None:
    # Commit the cleaned message: no code fences or preamble from the AI reply.
    message_text = commit_message.to_text()
    git_client.commit(message_text)
    view.show_success(message_text)


def _message_json(commit_message: CommitMessage) -> dict[str, object]:
    return {
        "text": commit_message.to_text(),
        "header": commit_message.header,
        "type": commit_message.type,
        "scope": commit_message.scope,
        "subject": commit_message.subject,
        "body": "\n".join(commit_message.body),
        "breaking": commit_message.breaking,
    }


def _commit_result(
    commit_message: CommitMessage, commit: str | None, notices: list[str]
) -> dict[str, object]:
    """The --json result of `diffsage commit`."""

    return {
        "ok": True,
        "committed": commit is not None,
        "commit": commit,
        "message": _message_json(commit_message),
        "notices": notices,
    }


def _check_file_name(ctx: typer.Context, value: str | None) -> str | None:
    """--check takes the next word as its file name, whatever it is: catch an option
    there, such as `--check --help`, instead of trying to read a file named --help."""

    if value is None or value == "-" or not value.startswith("-"):
        return value

    if value == "--help":
        typer.echo(ctx.get_help())
        raise typer.Exit()

    raise typer.BadParameter(
        f"needs a commit message file, or - for standard input (got '{value}'). To check "
        "a file whose name starts with -, write it as ./" + value + "."
    )


CheckOption = Annotated[
    str | None,
    typer.Option(
        "--check",
        metavar="FILE",
        help="Check a commit message file (- for stdin) against Conventional Commits, "
        "without the AI: for the commit-msg git hook and CI.",
        callback=_check_file_name,
    ),
]


def _read_message(source: str) -> str:
    if source == "-":
        return sys.stdin.read()

    try:
        return Path(source).read_text(encoding="utf-8", errors="replace")
    except OSError as error:
        raise UsageError(
            f"Cannot read the commit message file '{source}': {error.strerror}."
        ) from error


def _check_message(source: str, view: CommitView, json_output: bool) -> None:
    """`diffsage commit --check`: validate a message without generating one."""

    try:
        result = check_commit_message(_read_message(source), load_commit_policy())
    except CommitMessageCheckError as error:
        raise CommitMessageCheckError(
            f"The commit message does not follow Conventional Commits. {error.message}"
        ) from error

    if json_output:
        emit(
            {
                "ok": True,
                "valid": True,
                "skipped": result.skipped,
                "message": _message_json(result.message) if result.message else None,
            }
        )

    if result.skipped is not None:
        view.show_info(f"✓ Commit message accepted as written: {result.skipped}.")
    else:
        view.show_info("✓ Commit message follows Conventional Commits.")


@handle_command_errors("commit")
def commit(
    yes: YesOption = False,
    dry_run: DryRunOption = False,
    json_output: JsonOption = False,
    verbose: VerboseOption = False,  # noqa: ARG001 (used by handle_command_errors)
    check: CheckOption = None,
    provider: ProviderOverride = None,
    model: ModelOverride = None,
    base_url: BaseUrlOverride = None,
    profile: ProfileOverride = None,
    timeout: TimeoutOverride = None,
    max_retries: MaxRetriesOverride = None,
) -> None:
    """Generate a conventional commit message"""

    # First: a commit-msg hook or CI job needs no terminal, configuration or API key.
    if check is not None:
        if (
            yes
            or dry_run
            or any(
                value is not None
                for value in (provider, model, base_url, profile, timeout, max_retries)
            )
        ):
            raise UsageError(
                "--check cannot be combined with --yes, --dry-run or configuration overrides."
            )

        _check_message(check, CommitView(), json_output)
        return

    check_yes_and_dry_run(
        yes=yes, dry_run=dry_run, command="commit", action="committing", json_output=json_output
    )

    view = CommitView()

    settings = load_run_settings(
        command_line_overrides(
            provider=provider,
            model=model,
            base_url=base_url,
            profile=profile,
            timeout=timeout,
            max_retries=max_retries,
        )
    )

    policy = load_commit_policy()
    workflow = commit_workflow(settings, policy)
    git_client = workflow.git_client
    commit_service = workflow.commit_service
    editor = workflow.editor

    # Notices are shown as they happen and, with --json, also returned in the result.
    notices: list[str] = []

    def notice(message: str) -> None:
        notices.append(message)
        view.show_warning(message)

    with view.generating() as status:
        raw_message = generate_message(
            commit_service,
            on_attempt=lambda attempt, total: status.update(
                f"Generating commit message... Attempt {attempt}/{total}"
            ),
            on_notice=notice,
        )
        commit_message = CommitMessageParser.parse(raw_message, policy)

    view.show_generated()
    view.show_commit(commit_message)

    if dry_run:
        logger.info("Dry run: commit message shown, nothing committed.")
        view.show_info("Dry run: nothing was committed.")

        if json_output:
            emit(_commit_result(commit_message, None, notices))

        return

    if yes:
        broken = _broken_rules(commit_message, policy)

        if broken is not None:
            raise CommitMessageCheckError(
                f"Nothing was committed: the message breaks the repository rules. {broken}"
            )

        logger.info("Committing without asking (--yes).")
        _create_commit(git_client, view, commit_message)

        if json_output:
            emit(_commit_result(commit_message, git_client.current_commit(), notices))

        return

    # Text of an edit that did not parse; the next E reopens it so nothing typed is lost.
    pending_edit: str | None = None

    while True:
        choice = view.prompt_action()

        if choice in ("", "y"):
            broken = _broken_rules(commit_message, policy)

            if broken is not None:
                view.show_error(f"Not committed: the message breaks the repository rules. {broken}")
                view.show_warning("Press E to edit it, or R for a new suggestion.")
                continue

            logger.info("User selected commit.")
            _create_commit(git_client, view, commit_message)
            break

        if choice == "e":
            logger.info("User selected edit.")
            edited = editor.edit(pending_edit or commit_message.to_text())

            if edited is None:
                view.show_warning("Edit cancelled. The message below is unchanged.")
                view.show_commit(commit_message)
                continue

            try:
                commit_message = CommitMessageParser.parse(edited, policy)
            except InvalidCommitMessageError as error:
                pending_edit = edited
                view.show_error(error.message)
                view.show_warning(
                    "Your edit was kept. Press E to continue editing it. The message below "
                    "is unchanged, and Y commits it."
                )
            else:
                pending_edit = None

            view.show_commit(commit_message)
            continue

        if choice == "r":
            logger.info("User selected regenerate.")
            with view.generating() as status:
                raw_message = generate_message(
                    commit_service,
                    on_attempt=lambda attempt, total: status.update(
                        f"Generating commit message... Attempt {attempt}/{total}"
                    ),
                    on_notice=view.show_warning,
                )

            try:
                commit_message = CommitMessageParser.parse(raw_message, policy)
            except InvalidCommitMessageError as error:
                view.show_error(error.message)
                view.show_warning(
                    "The new suggestion could not be used. The message below is unchanged."
                )
            else:
                pending_edit = None
                view.show_generated()

            view.show_commit(commit_message)
            continue

        if choice == "n":
            logger.info("User cancelled commit.")
            view.show_cancelled()
            break

        view.show_invalid_option()
