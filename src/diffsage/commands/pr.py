import json
from collections.abc import Callable

import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import (
    DryRunOption,
    JsonOption,
    MaxRetriesOverride,
    ModelOverride,
    ProfileOverride,
    ProviderOverride,
    TimeoutOverride,
    VerboseOption,
    YesOption,
    check_yes_and_dry_run,
    command_line_overrides,
    load_run_settings,
)
from diffsage.config.paths import get_credentials_path
from diffsage.exceptions import InvalidPullRequestDraftError
from diffsage.git.client import GitClient
from diffsage.github.client import GitHubClient
from diffsage.logging.logger import get_logger
from diffsage.models.pull_request import PullRequestDraft
from diffsage.parsers.pull_request_parser import PullRequestParser
from diffsage.services.ai_service import AIService
from diffsage.services.credentials_service import CredentialService
from diffsage.services.editor_service import EditorService
from diffsage.services.git_service import GitService
from diffsage.services.github_service import GitHubService
from diffsage.services.prompt_service import PromptService
from diffsage.services.pull_request_analysis_service import (
    PullRequestAnalysisService,
)
from diffsage.services.pull_request_service import PullRequestService
from diffsage.storage.credentials_repository import CredentialsRepository
from diffsage.ui.json_output import emit
from diffsage.ui.pull_request_view import PullRequestView

logger = get_logger(__name__)


def _generate_draft(
    view: PullRequestView,
    pull_request_service: PullRequestService,
    base_branch: str,
    base_ref: str,
    notice: Callable[[str], None],
) -> PullRequestDraft:
    """Generate a draft under its own spinner, which shows the current attempt.

    Shared by the first generation and regenerate, so each spinner updates itself:
    regenerate used to update the first, already closed spinner instead.
    """

    with view.generating() as status:
        return pull_request_service.generate_draft(
            base_branch,
            on_attempt=lambda attempt, total: status.update(
                f"Generating pull request draft... Attempt {attempt}/{total}"
            ),
            on_notice=notice,
            base_ref=base_ref,
            on_info=notice,
        )


@handle_command_errors("pr")
def pr(
    base_branch: str | None = typer.Argument(
        None,
        help="Base branch to compare against. If omitted, DiffSage resolves it automatically.",
    ),
    yes: YesOption = False,
    dry_run: DryRunOption = False,
    json_output: JsonOption = False,
    verbose: VerboseOption = False,  # noqa: ARG001 (used by handle_command_errors)
    provider: ProviderOverride = None,
    model: ModelOverride = None,
    profile: ProfileOverride = None,
    timeout: TimeoutOverride = None,
    max_retries: MaxRetriesOverride = None,
) -> None:
    """Generate a pull request draft"""

    check_yes_and_dry_run(
        yes=yes,
        dry_run=dry_run,
        command="pr",
        action="creating the pull request",
        json_output=json_output,
    )

    view = PullRequestView()

    git_client = GitClient()
    github_client = GitHubClient()
    settings = load_run_settings(
        command_line_overrides(
            provider=provider,
            model=model,
            profile=profile,
            timeout=timeout,
            max_retries=max_retries,
        )
    )

    credential_path = get_credentials_path()
    credential_repository = CredentialsRepository(credential_path)
    credential_service = CredentialService(credential_repository)

    git_service = GitService(git_client)
    github_service = GitHubService(github_client)
    analysis_service = PullRequestAnalysisService()
    prompt_service = PromptService()
    editor_service = EditorService()

    ai_service = AIService(
        settings,
        credential_service,
    )

    parser = PullRequestParser()

    pull_request_service = PullRequestService(
        git_service=git_service,
        analysis_service=analysis_service,
        prompt_service=prompt_service,
        ai_service=ai_service,
        parser=parser,
        max_diff_characters=settings.max_diff_characters,
    )

    # Notices are shown as they happen and, with --json, also returned in the result.
    notices: list[str] = []

    def notice(message: str) -> None:
        notices.append(message)
        view.show_warning(message)

    # One spinner for all the checks, updated as they go. Origin is contacted once, at
    # the start, with the spinner paused: over SSH, Git may ask for a key's passphrase,
    # and a running spinner would erase that question.
    with view.checking("Checking your branch...") as status:
        with view.paused(status):
            git_service.update_from_origin()
            resolved_base_branch = git_service.resolve_base_branch(base_branch)

        head_branch = git_service.current_branch()

        status.update(f"Checking that origin has {head_branch}...")
        git_service.validate_remote_head(head_branch)

        status.update("Checking GitHub for an open pull request...")
        github_service.validate()
        # Before the AI call: GitHub would refuse a second open pull request at the end.
        github_service.ensure_no_open_pull_request(head_branch, resolved_base_branch)

        status.update(f"Comparing with origin/{resolved_base_branch}...")
        # Compare with the base as it is on origin, which is what GitHub will show.
        base_ref = git_service.base_comparison_ref(resolved_base_branch, on_notice=notice)

    view.show_branches(
        base_branch=resolved_base_branch,
        head_branch=head_branch,
    )

    draft = _generate_draft(view, pull_request_service, resolved_base_branch, base_ref, notice)

    view.show_generated(draft)

    def create_pull_request() -> str:
        with view.creating():
            pull_request_url = github_service.create_pull_request(
                draft=draft,
                base_branch=resolved_base_branch,
                head_branch=head_branch,
            )

        view.show_created(pull_request_url)
        return pull_request_url

    def result(url: str | None) -> dict[str, object]:
        """The --json result of `diffsage pr`."""

        return {
            "ok": True,
            "created": url is not None,
            "url": url,
            "base": resolved_base_branch,
            "head": head_branch,
            "title": draft.title,
            "body": github_service.pull_request_body(draft),
            "notices": notices,
        }

    if dry_run:
        logger.info("Dry run: pull request draft shown, nothing created.")
        view.show_info("Dry run: no pull request was created.")

        if json_output:
            emit(result(None))

        return

    if yes:
        logger.info("Creating the pull request without asking (--yes).")
        url = create_pull_request()

        if json_output:
            emit(result(url))

        return

    while True:
        choice = view.prompt_action()

        if choice in ("", "y"):
            logger.info("User accepted pull request draft.")
            create_pull_request()
            break

        if choice == "e":
            logger.info("User selected edit.")

            edited_content = editor_service.edit(
                json.dumps(
                    draft.to_dict(),
                    indent=2,
                )
            )

            if edited_content is None:
                view.show_warning("Edit cancelled. The draft is unchanged.")
                continue

            try:
                draft = parser.parse(edited_content)
            except InvalidPullRequestDraftError as error:
                view.show_error(error.message)
                continue

            view.show_generated(draft)
            continue

        if choice == "r":
            logger.info("User selected regenerate.")

            draft = _generate_draft(
                view, pull_request_service, resolved_base_branch, base_ref, notice
            )

            view.show_generated(draft)
            continue

        if choice == "n":
            logger.info("User cancelled pull request generation.")
            view.show_cancelled()
            break

        view.show_invalid_option()
