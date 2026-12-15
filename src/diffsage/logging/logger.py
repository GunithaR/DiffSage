import logging
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler

from diffsage.config.paths import get_log_file_path

# The log file is rotated at about 1 MB, keeping three old files (diffsage.log.1 to .3),
# so it can never grow without limit.
LOG_FILE_MAX_BYTES = 1_000_000
LOG_FILE_BACKUPS = 3

_CONFIGURED = False


class _LogFileHandler(RotatingFileHandler):
    """The log file. A problem writing it never interrupts or clutters a command.

    logging's default is to print a traceback to stderr, which would happen, for example,
    on Windows when another DiffSage run holds the file while this one rotates it.
    """

    def handleError(self, record: logging.LogRecord) -> None:
        pass


class _VerboseHandler(logging.Handler):
    """--verbose: DiffSage's own log records on stderr, with the time since the start.

    Writes to whatever sys.stderr is when a record arrives, not when the handler was
    made, so a Rich spinner that redirects stderr prints these lines above itself
    instead of being overwritten by them.
    """

    def __init__(self, started: float) -> None:
        super().__init__(logging.DEBUG)
        self._started = started
        self.addFilter(logging.Filter("diffsage"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            elapsed = record.created - self._started
            sys.stderr.write(f"[{elapsed:6.2f}s] {record.getMessage()}\n")
            sys.stderr.flush()
        except Exception:
            self.handleError(record)


def configure_logging(level: int = logging.INFO) -> None:
    """Configure the application's logging."""

    global _CONFIGURED

    if _CONFIGURED:
        return

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # delay: the file is opened at the first record, not for runs that log nothing.
    file_handler = _LogFileHandler(
        get_log_file_path(),
        maxBytes=LOG_FILE_MAX_BYTES,
        backupCount=LOG_FILE_BACKUPS,
        encoding="utf-8",
        delay=True,
    )
    # Its own level, so --verbose (which lowers the root level) does not fill the file.
    file_handler.setLevel(level)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    root_logger.addHandler(file_handler)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("google_genai").setLevel(logging.WARNING)

    _CONFIGURED = True


@contextmanager
def verbose_output(enabled: bool) -> Iterator[None]:
    """While active, show DiffSage's log records, debug details included, on stderr.

    What is logged is written for this: decisions, sizes, counts and timings, never the
    diff, the prompt, the AI's reply or a key.
    """

    if not enabled:
        yield
        return

    root_logger = logging.getLogger()
    previous_level = root_logger.level
    handler = _VerboseHandler(started=time.time())

    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(handler)

    try:
        yield
    finally:
        root_logger.removeHandler(handler)
        root_logger.setLevel(previous_level)


def get_logger(name: str) -> logging.Logger:
    """Return a logger."""

    return logging.getLogger(name)
