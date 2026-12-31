"""The composition root: the one place that builds the objects each command works with.

A command asks for a ready-made workflow and only drives it: show, ask, commit, create.
Which clients, repositories and services exist, and how they are connected, is decided
here, so a new dependency (for example a second provider's client) changes this file
and not every command. Tests replace one function instead of patching each class.
"""

import sys
from dataclasses import dataclass

from diffsage.config.paths import get_credentials_path
from diffsage.config.settings import Settings
from diffsage.git.client import GitClient
from diffsage.github.client import GitHubClient
from diffsage.models.commit_policy import DEFAULT_COMMIT_POLICY, CommitPolicy
from diffsage.parsers.pull_request_parser import PullRequestParser
from diffsage.services.ai_service import AIService
from diffsage.services.commit_service import CommitService
from diffsage.services.credentials_service import CredentialService
from diffsage.services.editor_service import EditorService
from diffsage.services.git_service import GitService
from diffsage.services.github_service import GitHubService
from diffsage.services.hook_service import HookService, lasting_python
from diffsage.services.prompt_service import PromptService
from diffsage.services.pull_request_analysis_service import PullRequestAnalysisService
from diffsage.services.pull_request_service import PullRequestService
from diffsage.services.release_overview_service import ReleaseOverviewService
from diffsage.storage.credentials_repository import CredentialsRepository


def credential_service() -> CredentialService:
    """Credentials stored in the user's credentials file, or DIFFSAGE_API_KEY."""

    return CredentialService(CredentialsRepository(get_credentials_path()))


def hook_service() -> HookService:
    """Hooks for the repository in the current folder, run by this same Python."""

    return HookService(GitClient(), lasting_python(sys.executable))


@dataclass(frozen=True, slots=True)
class CommitWorkflow:
    """What `diffsage commit` needs to generate, edit and create a commit."""

    git_client: GitClient
    commit_service: CommitService
    editor: EditorService


def commit_workflow(
    settings: Settings, policy: CommitPolicy = DEFAULT_COMMIT_POLICY
) -> CommitWorkflow:
    """Build `diffsage commit`'s objects, drafting by the repository's commit rules.
    Fails early if no API key can be found."""

    git_client = GitClient()

    return CommitWorkflow(
        git_client=git_client,
        commit_service=CommitService(
            git_client,
            GitService(git_client),
            PromptService(),
            AIService(settings, credential_service()),
            max_diff_characters=settings.max_diff_characters,
            policy=policy,
        ),
        editor=EditorService(),
    )


@dataclass(frozen=True, slots=True)
class PullRequestWorkflow:
    """What `diffsage pr` needs to check the branch, draft, edit and create a PR."""

    git_service: GitService
    github_service: GitHubService
    pull_request_service: PullRequestService
    parser: PullRequestParser
    editor: EditorService


def pull_request_workflow(settings: Settings) -> PullRequestWorkflow:
    """Build `diffsage pr`'s objects. Fails early if no API key can be found."""

    git_service = GitService(GitClient())
    parser = PullRequestParser()

    return PullRequestWorkflow(
        git_service=git_service,
        github_service=GitHubService(GitHubClient()),
        pull_request_service=PullRequestService(
            git_service=git_service,
            analysis_service=PullRequestAnalysisService(),
            prompt_service=PromptService(),
            ai_service=AIService(settings, credential_service()),
            parser=parser,
            max_diff_characters=settings.max_diff_characters,
        ),
        parser=parser,
        editor=EditorService(),
    )


def release_overview_service(settings: Settings) -> ReleaseOverviewService:
    """What `diffsage release-notes --overview` asks the AI with. Fails early if no API
    key can be found."""

    return ReleaseOverviewService(
        PromptService(),
        AIService(settings, credential_service()),
        max_characters=settings.max_diff_characters,
    )
