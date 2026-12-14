"""Whether a person can answer prompts: is standard input a real terminal?"""

import sys
from typing import TextIO


def _is_windows_console(fileno: int) -> bool:
    """True if the file descriptor is a real Windows console."""

    if sys.platform != "win32":
        return False

    import ctypes
    import msvcrt

    mode = ctypes.c_uint32()
    handle = msvcrt.get_osfhandle(fileno)
    return bool(ctypes.windll.kernel32.GetConsoleMode(handle, ctypes.byref(mode)))


def is_interactive(stream: TextIO) -> bool:
    """True if `stream` is a terminal a person is typing into.

    On Windows, isatty() is also true for the NUL device, which CI jobs and scripts
    often give as standard input. Only a real console answers GetConsoleMode, so that is
    asked as well.
    """

    try:
        if not stream.isatty():
            return False

        if sys.platform == "win32":
            return _is_windows_console(stream.fileno())
    except (OSError, ValueError):
        # A closed or replaced stream (for example in a test runner): no person there.
        return False

    return True
