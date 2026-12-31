import functools
from collections.abc import Callable

import typer

from diffsage.exceptions import DiffSageError
from diffsage.exit_codes import ExitCode
from diffsage.logging.logger import get_logger, verbose_output
from diffsage.ui.base import BaseView
from diffsage.ui.json_output import emit, is_json_mode, json_mode

logger = get_logger(__name__)

UNEXPECTED_ERROR_MESSAGE = (
    "An unexpected error occurred. Please check the log file for more details."
)


def _fail(code: int, message: str) -> None:
    """In JSON mode, also report the failure as the command's JSON result."""

    if is_json_mode():
        emit(
            {
                "ok": False,
                "error": {
                    "code": int(code),
                    "kind": ExitCode(code).name.lower(),
                    "message": message,
                },
            }
        )


def handle_command_errors[**P, R](
    command: str, stderr: bool = False
) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Turn errors raised by a CLI command into a message and an exit status.

    - DiffSageError: its message is shown and the process exits with its exit_code.
    - Typer control flow (Exit, Abort, BadParameter): passed through untouched, so
      --help, --version and argument validation keep working. Typer vendors its own
      copy of Click, so these must be Typer's classes, not the `click` package's.
    - Ctrl+C: reported as interrupted, with exit code 130.
    - Anything else: logged with a traceback and reported as an unexpected error.

    A command called with --json (a `json_output` argument) runs in JSON mode: people's
    output goes to stderr, and a failure is also written to stdout as
    {"ok": false, "error": {"code", "kind", "message"}}. One called with --verbose (a
    `verbose` argument) also shows its log records on stderr, its failure included.

    `stderr`: for a command whose stdout is saved to a file (`> notes.md`), so that a
    failure is seen on the terminal and not written into that file.
    """

    def _run(func: Callable[P, R], *args: P.args, **kwargs: P.kwargs) -> R:
        view = BaseView(stderr=stderr)

        try:
            return func(*args, **kwargs)

        except (typer.Exit, typer.Abort, typer.BadParameter):
            raise

        except DiffSageError as error:
            logger.warning("%s command failed: %s", command, error.message)
            view.show_error(error.message)
            _fail(error.exit_code, error.message)
            raise SystemExit(error.exit_code) from None

        except KeyboardInterrupt:
            logger.info("%s command interrupted.", command)
            view.show_warning("Interrupted.")
            _fail(ExitCode.INTERRUPTED, "Interrupted.")
            raise SystemExit(ExitCode.INTERRUPTED) from None

        except Exception:
            logger.exception("Unexpected error while executing %s command.", command)
            view.show_error(UNEXPECTED_ERROR_MESSAGE)
            _fail(ExitCode.ERROR, UNEXPECTED_ERROR_MESSAGE)
            raise SystemExit(ExitCode.ERROR) from None

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            with (
                json_mode(bool(kwargs.get("json_output", False))),
                verbose_output(bool(kwargs.get("verbose", False))),
            ):
                return _run(func, *args, **kwargs)

        return wrapper

    return decorator
