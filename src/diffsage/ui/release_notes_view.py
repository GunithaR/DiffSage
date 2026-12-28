import typer
from rich.console import Console

from diffsage.models.release_notes import ReleaseChanges


class ReleaseNotesView:
    """The notes go to stdout exactly as written, so `> notes.md` saves them; everything
    said about them goes to stderr."""

    def show_left_out(self, changes: ReleaseChanges) -> None:
        left_out = []

        if changes.merges:
            left_out.append(f"{changes.merges} merge commit{'s' if changes.merges > 1 else ''}")
        if changes.reverted:
            left_out.append(f"{changes.reverted} commits that undo each other")

        if left_out:
            Console(stderr=True).print(
                f"[dim]Left out: {' and '.join(left_out)}.[/dim]", highlight=False
            )

    def write(self, notes: str) -> None:
        typer.echo(notes, nl=False)
