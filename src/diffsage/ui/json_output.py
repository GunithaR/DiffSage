"""Machine-readable output for --json: one JSON document on stdout, and nothing else.

While JSON mode is on, views print everything meant for people (spinners, notices,
messages) to stderr instead, so CI logs still show it but stdout stays parseable.
"""

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

_JSON_MODE: ContextVar[bool] = ContextVar("json_mode", default=False)


def is_json_mode() -> bool:
    return _JSON_MODE.get()


@contextmanager
def json_mode(enabled: bool) -> Iterator[None]:
    token = _JSON_MODE.set(enabled)

    try:
        yield
    finally:
        _JSON_MODE.reset(token)


def emit(document: dict[str, Any]) -> None:
    """Write the command's JSON result to stdout.

    ASCII-escaped (the json default), so the document stays valid even where stdout
    cannot encode other characters.
    """

    sys.stdout.write(json.dumps(document, indent=2) + "\n")
    sys.stdout.flush()
