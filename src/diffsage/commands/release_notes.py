from typing import Annotated

import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import (
    BaseUrlOverride,
    MaxRetriesOverride,
    ModelOverride,
    ProfileOverride,
    ProviderOverride,
    TimeoutOverride,
    VerboseOption,
    command_line_overrides,
    load_run_settings,
)
from diffsage.commands.wiring import release_overview_service
from diffsage.config.policy import load_commit_policy
from diffsage.exceptions import UsageError
from diffsage.git.client import GitClient
from diffsage.services.release_compatibility import requirements
from diffsage.services.release_notes_service import group_changes, markdown_notes
from diffsage.ui.release_notes_view import ReleaseNotesView

OverviewOption = Annotated[
    bool,
    typer.Option(
        "--overview",
        help="Start with an overview paragraph written by the AI, which is sent the commit "
        "list below it and no code.",
    ),
]

TitleOption = Annotated[
    str | None,
    typer.Option("--title", help="Start with this title, such as 'Shop v1.1.0: checkout'."),
]


@handle_command_errors("release-notes", stderr=True)
def release_notes(
    revision_range: str = typer.Argument(
        ..., metavar="OLD..NEW", help="The releases to compare, such as v1.0.0..v1.1.0."
    ),
    overview: OverviewOption = False,
    title: TitleOption = None,
    verbose: VerboseOption = False,  # noqa: ARG001 (used by handle_command_errors)
    provider: ProviderOverride = None,
    model: ModelOverride = None,
    base_url: BaseUrlOverride = None,
    profile: ProfileOverride = None,
    timeout: TimeoutOverride = None,
    max_retries: MaxRetriesOverride = None,
) -> None:
    """Write release notes from the commits between two tags, as Markdown on stdout.

    Overview, Highlights, the changes by type, and Compatibility. Only the overview
    (--overview) is written by the AI.
    """

    overrides = command_line_overrides(
        provider=provider,
        model=model,
        base_url=base_url,
        profile=profile,
        timeout=timeout,
        max_retries=max_retries,
    )

    if overrides and not overview:
        raise UsageError(f"{', '.join(overrides)} is only used with --overview.")

    view = ReleaseNotesView()
    git_client = GitClient()
    changes = group_changes(git_client, revision_range, load_commit_policy())
    view.show_left_out(changes)

    paragraph = None

    # Nothing to summarise when every commit was undone again.
    if overview and changes.sections:
        service = release_overview_service(load_run_settings(overrides))

        with view.generating() as status:
            paragraph = service.write(
                changes,
                on_attempt=lambda attempt, total: status.update(
                    f"Writing the overview... Attempt {attempt}/{total}"
                ),
                on_notice=view.show_warning,
            )

        view.show_overview_written()

    view.write(
        markdown_notes(
            changes,
            # One line, whatever was pasted in.
            title=" ".join(title.split()) if title else None,
            overview=paragraph,
            compatibility=requirements(git_client, revision_range),
        )
    )
