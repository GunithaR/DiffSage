import logging
import sys
from importlib.metadata import version

import typer

from diffsage.commands.auth import app as auth_app
from diffsage.commands.check_commits import check_commits
from diffsage.commands.commit import commit
from diffsage.commands.config import app as config_app
from diffsage.commands.doctor import doctor
from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.hooks import app as hooks_app
from diffsage.commands.init import init
from diffsage.commands.pr import pr
from diffsage.commands.release_notes import release_notes
from diffsage.config.loader import load_settings
from diffsage.exceptions import ConfigError
from diffsage.logging.logger import configure_logging

app = typer.Typer(help="DiffSage: AI-aware Git workflow toolkit")


def version_callback(value: bool) -> None:
    if value:
        typer.echo(version("diffsage"))
        raise typer.Exit()


def _replace_unprintable_output() -> None:
    """Print characters the output cannot encode as "?" instead of crashing.

    DiffSage's messages use symbols such as ✗ and ✓. Where the output is not UTF-8 (an
    ASCII locale, as in some minimal CI and Docker images), printing them raised
    UnicodeEncodeError, so every error became a traceback.
    """

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)

        if reconfigure is not None:
            reconfigure(errors="replace")


@app.callback()
@handle_command_errors("diffsage")
def main(
    _version: bool = typer.Option(
        False,
        "--version",
        # -v as in `git -v`; -V as in `pip -V` and `python -V`. On commit and pr, -v is
        # kept free for --verbose, as in `git commit -v`.
        "-v",
        "-V",
        callback=version_callback,
        is_eager=True,
        help="Show the DiffSage version.",
    ),
) -> None:
    """
    Initialize DiffSage.
    """
    # First, so even an error found while loading the configuration can be printed.
    _replace_unprintable_output()

    try:
        settings = load_settings()
    except ConfigError:
        # Start the log file at the default level so the command's error is written there.
        # The error itself is reported by the command: commit and pr load the
        # configuration again inside their own error handling, which honours --json;
        # config and doctor are built to work with a broken configuration, and auth does
        # not use it.
        configure_logging()
        return

    configure_logging(
        getattr(
            logging,
            settings.log_level.upper(),
            logging.INFO,
        )
    )


app.command()(doctor)
app.command()(commit)
app.command()(pr)
app.command()(init)
app.command("check-commits")(check_commits)
app.command("release-notes")(release_notes)

app.add_typer(
    config_app,
    name="config",
)
app.add_typer(
    auth_app,
    name="auth",
)
app.add_typer(
    hooks_app,
    name="hooks",
)
