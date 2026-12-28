import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.config.policy import load_commit_policy
from diffsage.git.client import GitClient
from diffsage.services.release_notes_service import group_changes, markdown_changes
from diffsage.ui.release_notes_view import ReleaseNotesView


@handle_command_errors("release-notes")
def release_notes(
    revision_range: str = typer.Argument(
        ..., metavar="OLD..NEW", help="The releases to compare, such as v1.0.0..v1.1.0."
    ),
) -> None:
    """Write release notes from the commits between two tags, as Markdown on stdout."""

    changes = group_changes(GitClient(), revision_range, load_commit_policy())

    view = ReleaseNotesView()
    view.show_left_out(changes)
    view.write(markdown_changes(changes))
