import re
from collections.abc import Callable
from dataclasses import replace

from diffsage.exceptions import (
    CommitMessageCheckError,
    InvalidCommitMessageError,
    NoStagedChangesError,
    NotGitRepositoryError,
)
from diffsage.git.client import GitClient
from diffsage.logging.logger import get_logger
from diffsage.models.commit_policy import DEFAULT_COMMIT_POLICY, CommitPolicy
from diffsage.parsers.commit_message_parser import CommitMessageParser, check_commit_message
from diffsage.services.ai_service import AIService
from diffsage.services.diff_sanitizer import (
    MAX_DIFF_CHARACTERS,
    RAISE_LIMIT_HINT,
    describe,
    sanitize,
)
from diffsage.services.git_service import GitService
from diffsage.services.prompt_service import PromptService

logger = get_logger(__name__)


class CommitService:
    def __init__(
        self,
        git_client: GitClient,
        git_service: GitService,
        prompt_service: PromptService,
        ai_service: AIService,
        max_diff_characters: int = MAX_DIFF_CHARACTERS,
        policy: CommitPolicy = DEFAULT_COMMIT_POLICY,
    ) -> None:
        self._policy = policy
        self._git_client = git_client
        self._max_diff_characters = max_diff_characters
        self._git_service = git_service
        self._prompt_service = prompt_service
        self._ai_service = ai_service

    def generate_commit_message(
        self,
        on_attempt: Callable[[int, int], None] | None = None,
        on_notice: Callable[[str], None] | None = None,
    ) -> str:
        if not self._git_client.is_git_repository():
            raise NotGitRepositoryError

        if not self._git_client.staged_diff():
            raise NoStagedChangesError

        context = self._git_service.build_commit_context()

        staged = sanitize(context.staged_diff, max_characters=self._max_diff_characters)

        for line in describe("Staged diff", context.staged_diff, staged, self._max_diff_characters):
            logger.debug(line)

        context = replace(context, staged_diff=staged.text)
        notes = staged.notices()

        for note in notes:
            logger.info("Diff sanitized: %s", note)

            if on_notice is not None:
                on_notice(note)

        # Only the user is told how to raise the limit; the AI does not need to know.
        if staged.cut and on_notice is not None:
            on_notice(RAISE_LIMIT_HINT)

        ticket = self._branch_ticket(context.branch, on_notice)
        prompt = self._prompt_service.build_commit_prompt(context, notes, self._policy, ticket)

        logger.info("Generating commit message.")
        message = self._ai_service.ask(prompt, on_attempt=on_attempt).content
        broken = self._broken_rules(message, ticket)

        if broken is not None:
            # One more try with the problems spelled out: the AI usually fixes them.
            logger.info("The draft broke the repository rules; asking once more.")
            prompt = self._prompt_service.build_commit_prompt(
                context, notes, self._policy, ticket, broken_rules=broken
            )
            message = self._ai_service.ask(prompt, on_attempt=on_attempt).content
            broken = self._broken_rules(message, ticket)

            if broken is not None and on_notice is not None:
                on_notice(f"The draft still breaks the repository rules: {broken}")

        logger.info("Commit message generated successfully.")

        return self._with_ticket(message, ticket)

    def _branch_ticket(self, branch: str, on_notice: Callable[[str], None] | None) -> str | None:
        """The ticket in the branch name (feature/SHOP-42-cart -> SHOP-42), when the
        rules require one."""

        pattern = self._policy.ticket_pattern

        if not self._policy.ticket_required or pattern is None:
            return None

        match = re.search(pattern, branch)

        if match is None:
            if on_notice is not None:
                on_notice(
                    f"No ticket matching '{pattern}' in the branch name '{branch}': add the "
                    "ticket to the message before committing."
                )
            return None

        return match.group(0)

    def _broken_rules(self, message: str, ticket: str | None) -> str | None:
        """What the draft breaks, by the same check as a message written by a person; None
        when it follows the rules, or when it cannot be read at all (the command reports
        that itself, as before)."""

        try:
            text = CommitMessageParser.parse(message, self._policy).to_text()
        except InvalidCommitMessageError:
            return None

        try:
            # As it will be committed: with the ticket footer DiffSage adds itself.
            check_commit_message(self._with_ticket(text, ticket), self._policy)
        except CommitMessageCheckError as error:
            return error.message

        return None

    def _with_ticket(self, message: str, ticket: str | None) -> str:
        """Add the branch's ticket as a footer if the draft left it out. Done here, not
        left to the AI, because the commit is rejected without it."""

        pattern = self._policy.ticket_pattern

        if ticket is None or pattern is None or re.search(pattern, message):
            return message

        return f"{message.rstrip()}\n\nRefs: {ticket}"
