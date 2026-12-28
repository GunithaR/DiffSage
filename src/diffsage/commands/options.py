"""Command-line options shared by commands that generate something for review."""

import sys
from typing import Annotated, Any

import typer

from diffsage.config.loader import load_settings
from diffsage.config.paths import display_path
from diffsage.config.resolver import configuration_sources
from diffsage.config.settings import Settings
from diffsage.exceptions import NoTerminalError, UsageError
from diffsage.logging.logger import get_logger
from diffsage.terminal import is_interactive

logger = get_logger(__name__)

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

# -v as in `git commit -v`; on `diffsage` itself, -v is the version.
VerboseOption = Annotated[
    bool,
    typer.Option(
        "--verbose",
        "-v",
        help=(
            "Show on stderr what DiffSage decided and how long each step took. "
            "Never shows the diff, the prompt or keys."
        ),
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
BaseUrlOverride = Annotated[
    str | None,
    typer.Option(
        "--base-url",
        help="Address of an OpenAI-compatible server, such as http://localhost:11434/v1.",
        rich_help_panel=OVERRIDES_PANEL,
    ),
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
    base_url: str | None,
    profile: str | None,
    timeout: int | None,
    max_retries: int | None,
) -> dict[str, Any]:
    """The override flags that were given, by flag name (see COMMAND_LINE_OPTIONS)."""

    given = {
        "--provider": provider,
        "--model": model,
        "--base-url": base_url,
        "--profile": profile,
        "--timeout": timeout,
        "--max-retries": max_retries,
    }

    return {flag: value for flag, value in given.items() if value is not None}


def load_run_settings(overrides: dict[str, Any]) -> Settings:
    """Load the settings for this run, and say (under --verbose) where they came from."""

    settings = load_settings(overrides)
    sources = configuration_sources(overrides)

    described = ["built-in defaults"]

    if sources.global_file is not None:
        described.append(f"global file {display_path(sources.global_file)}")
    if sources.local_file is not None:
        described.append(f"local file {display_path(sources.local_file)}")
    if sources.environment:
        described.append("environment " + ", ".join(sources.environment))
    if sources.command_line:
        described.append("command line " + ", ".join(sources.command_line))

    logger.debug("Configuration from: %s (later ones win).", "; ".join(described))
    logger.debug(
        "Settings: provider %s, model %s, server %s, credential profile '%s', timeout %d s, "
        "%d retries, output limit %d tokens, diff limit %s characters.",
        settings.provider,
        settings.ai_model,
        settings.base_url or "default",
        settings.credential_profile,
        settings.timeout,
        settings.max_retries,
        settings.max_output_tokens,
        f"{settings.max_diff_characters:,}",
    )

    return settings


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
