"""The log file: rotated, UTF-8, never in the way, and not filled by --verbose."""

import logging
import logging.handlers

import pytest

from diffsage.logging import logger as diffsage_logging
from diffsage.logging.logger import (
    LOG_FILE_BACKUPS,
    configure_logging,
    get_logger,
    verbose_output,
)


@pytest.fixture
def log_file(isolated_env, monkeypatch):
    """Configure real file logging for one test, then put the root logger back."""

    root_logger = logging.getLogger()
    handlers, level = list(root_logger.handlers), root_logger.level
    monkeypatch.setattr(diffsage_logging, "_CONFIGURED", False)

    yield isolated_env.log_dir / "diffsage.log"

    for handler in root_logger.handlers:
        if handler not in handlers:
            handler.close()
    root_logger.handlers = handlers
    root_logger.setLevel(level)


def file_handler() -> logging.handlers.RotatingFileHandler:
    return next(
        handler
        for handler in logging.getLogger().handlers
        if isinstance(handler, logging.handlers.RotatingFileHandler)
    )


def test_log_file_is_rotated_instead_of_growing_forever(log_file, monkeypatch) -> None:
    monkeypatch.setattr(diffsage_logging, "LOG_FILE_MAX_BYTES", 2_000)
    configure_logging()

    for number in range(200):
        get_logger("diffsage.test").info("line %d %s", number, "x" * 50)

    assert log_file.stat().st_size <= 2_000
    backups = sorted(path.name for path in log_file.parent.glob("diffsage.log.*"))
    assert backups == [f"diffsage.log.{n}" for n in range(1, LOG_FILE_BACKUPS + 1)]


def test_log_file_is_utf8(log_file) -> None:
    """Regression: without an encoding, Windows wrote the log in its ANSI code page,
    where messages with ✓ or ✗ could not be written."""

    configure_logging()
    get_logger("diffsage.test").info("✓ done ✗ failed")
    file_handler().flush()

    assert "✓ done ✗ failed" in log_file.read_text(encoding="utf-8")


@pytest.mark.usefixtures("log_file")
def test_a_log_file_problem_prints_nothing(capsys) -> None:
    configure_logging()
    record = logging.LogRecord("diffsage.test", logging.INFO, __file__, 1, "x", None, None)

    file_handler().handleError(record)

    assert capsys.readouterr().err == ""


def test_verbose_details_reach_stderr_but_not_the_log_file(log_file, capsys) -> None:
    configure_logging(logging.INFO)
    log = get_logger("diffsage.test")

    with verbose_output(True):
        log.debug("detail for --verbose")
        log.info("ordinary event")
        get_logger("urllib3").debug("third-party noise")

    file_handler().flush()
    written = log_file.read_text(encoding="utf-8")
    shown = capsys.readouterr().err

    assert "detail for --verbose" in shown
    assert "ordinary event" in shown
    assert "third-party noise" not in shown
    assert "detail for --verbose" not in written
    assert "ordinary event" in written


def test_debug_log_level_keeps_verbose_details_in_the_file(log_file) -> None:
    configure_logging(logging.DEBUG)

    get_logger("diffsage.test").debug("detail for the file")
    file_handler().flush()

    assert "detail for the file" in log_file.read_text(encoding="utf-8")
