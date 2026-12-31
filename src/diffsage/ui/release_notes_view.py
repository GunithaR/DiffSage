from collections.abc import Iterator
from contextlib import contextmanager

import typer
from rich.status import Status

from diffsage.models.release_notes import ReleaseChanges
from diffsage.ui.base import BaseView


class ReleaseNotesView(BaseView):
    """The notes go to stdout exactly as written, so `> notes.md` saves them; everything
    said about them goes to stderr."""

    def __init__(self) -> None:
        super().__init__(stderr=True)

    @contextmanager
    def generating(self) -> Iterator[Status]:
        with self._console.status("Writing the overview...") as status:
            yield status

    def show_left_out(self, changes: ReleaseChanges) -> None:
        left_out = []

        if changes.merges:
            left_out.append(f"{changes.merges} merge commit{'s' if changes.merges > 1 else ''}")
        if changes.reverted:
            left_out.append(f"{changes.reverted} commits that undo each other")

        if left_out:
            self._console.print(f"[dim]Left out: {' and '.join(left_out)}.[/dim]", highlight=False)

    def show_overview_written(self) -> None:
        self._console.print(
            "[bold green]✓ The AI wrote the overview: check it before publishing.[/bold green]"
        )

    def write(self, notes: str) -> None:
        typer.echo(notes, nl=False)
