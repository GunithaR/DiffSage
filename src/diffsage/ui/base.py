from rich.console import Console

from diffsage.ui.json_output import is_json_mode


class BaseView:
    def __init__(self, stderr: bool = False) -> None:
        # With --json, stdout is reserved for the JSON result. `stderr` is for commands
        # whose stdout is always their result.
        self._console = Console(stderr=stderr or is_json_mode())

    def show_error(self, message: str) -> None:
        self._console.print(f"[red]✗ {message}[/red]")

    def show_warning(self, message: str) -> None:
        self._console.print(f"[yellow]! {message}[/yellow]")

    def show_info(self, message: str) -> None:
        self._console.print(message)
