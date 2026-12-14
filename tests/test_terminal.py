import io
import sys

import pytest

from diffsage import terminal
from diffsage.terminal import is_interactive


class FakeStream(io.StringIO):
    def __init__(self, tty: bool) -> None:
        super().__init__()
        self._tty = tty

    def isatty(self) -> bool:
        return self._tty

    def fileno(self) -> int:
        return 0


def test_a_pipe_or_file_is_not_interactive() -> None:
    assert is_interactive(FakeStream(tty=False)) is False


def test_a_terminal_is_interactive_on_macos_and_linux(monkeypatch) -> None:
    monkeypatch.setattr(terminal.sys, "platform", "darwin")

    assert is_interactive(FakeStream(tty=True)) is True


@pytest.mark.parametrize(("console", "expected"), [(True, True), (False, False)])
def test_on_windows_only_a_real_console_is_interactive(monkeypatch, console, expected) -> None:
    """Regression: on Windows isatty() is also true for the NUL device that CI jobs give
    as standard input, so DiffSage went on to call the AI and then failed."""

    monkeypatch.setattr(terminal.sys, "platform", "win32")
    monkeypatch.setattr(terminal, "_is_windows_console", lambda _fileno: console)

    assert is_interactive(FakeStream(tty=True)) is expected


def test_a_closed_stream_is_not_interactive() -> None:
    stream = io.StringIO()
    stream.close()

    assert is_interactive(stream) is False


@pytest.mark.skipif(sys.platform != "win32", reason="the Windows console API")
def test_the_nul_device_is_not_interactive_on_windows() -> None:
    with open("NUL") as nul:
        assert nul.isatty() is True  # the quirk this module works around
        assert is_interactive(nul) is False
