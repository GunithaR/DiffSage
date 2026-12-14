"""Command-line options shared by commands that generate something for review."""

import sys
from typing import Annotated, Any

import typer

from diffsage.exceptions import NoTerminalError, UsageError
from diffsage.terminal import is_interactive

YES_HELP = "Accept the generated result without asking (for scripts and CI)."
DRY_RUN_HELP = "Show the generated result without applying it, and without asking."

# Annotated keeps a plain False default, so the commands can also be called as ordinary
# functions (tests do); `= typer.Option(False, ...)` would make the default a truthy object.
YesOption = Annotated[bool, typer.Option("--yes", "-y", help=YES_HELP)]
DryRunOption = Annotated[bool, typer.Option("--dry-run", help=DRY_RUN_HELP)]
JsonOption = Annotated[
    bool,
    typer.Option(
        "--json",
        help="Print the result as JSON on stdout; messages for people go to stderr.",
    ),
]


OVERRIDES_PANEL = "Configuration overrides (this run only)"
ProviderOverride = Annotated[
    str | None,
    typer.Option("--provider", help="AI provider to use.", rich_help_panel=OVERRIDES_PANEL),
]
ModelOverride = Annotated[
    str | None,
    typer.Option("--model", help="AI model to use.", rich_help_panel=OVERRIDES_PANEL),
]
ProfileOverride = Annotated[
    str | None,
    typer.Option(
        "--profile", help="Stored credential profile to use.", rich_help_panel=OVERRIDES_PANEL
    ),
]
TimeoutOverride = Annotated[
    int | None,
    typer.Option(
        "--timeout", help="AI request timeout in seconds.", rich_help_panel=OVERRIDES_PANEL
    ),
]
MaxRetriesOverride = Annotated[
    int | None,
    typer.Option(
        "--max-retries", help="Retries for failed AI requests.", rich_help_panel=OVERRIDES_PANEL
    ),
]


def command_line_overrides(
    *,
    provider: str | None,
    model: str | None,
    profile: str | None,
    timeout: int | None,
    max_retries: int | None,
) -> dict[str, Any]:
    """The override flags that were given, by flag name (see COMMAND_LINE_OPTIONS)."""

    given = {
        "--provider": provider,
        "--model": model,
        "--profile": profile,
        "--timeout": timeout,
        "--max-retries": max_retries,
    }

    return {flag: value for flag, value in given.items() if value is not None}


def stdin_is_terminal() -> bool:
    return is_interactive(sys.stdin)


def check_yes_and_dry_run(
    *, yes: bool, dry_run: bool, command: str, action: str, json_output: bool = False
) -> None:
    """Reject option combinations that cannot work, before anything is generated.

    --yes applies the result and --dry-run never applies it, so they cannot be combined.
    Without either, the command asks before `action`; with no terminal to ask in (CI,
    git hooks, pipes) it would otherwise spend an AI request and then fail, or hang
    waiting for an answer that never comes.
    """

    if yes and dry_run:
        raise typer.BadParameter(
            "--yes and --dry-run cannot be used together.", param_hint="'--yes' / '--dry-run'"
        )

    if json_output and not (yes or dry_run):
        raise UsageError(
            f"diffsage {command} --json needs --yes or --dry-run: a prompt cannot be "
            "answered while the result is printed as JSON."
        )

    if not (yes or dry_run) and not stdin_is_terminal():
        raise NoTerminalError(
            f"diffsage {command} needs a terminal to ask before {action}. In scripts and CI, "
            f"add --yes to go ahead without asking, or --dry-run to only show the result."
        )
