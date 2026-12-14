import logging

from diffsage.config.paths import get_log_directory

_CONFIGURED = False


def configure_logging(level: int = logging.INFO) -> None:
    """Configure the application's logging."""

    global _CONFIGURED

    if _CONFIGURED:
        return

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    log_file = get_log_directory() / "diffsage.log"

    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )
    root_logger.addHandler(file_handler)

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("google_genai").setLevel(logging.WARNING)

    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a logger."""

    return logging.getLogger(name)
