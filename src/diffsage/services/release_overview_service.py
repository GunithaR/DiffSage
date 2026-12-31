from collections.abc import Callable

from diffsage.exceptions import InvalidReleaseOverviewError
from diffsage.logging.logger import get_logger
from diffsage.models.release_notes import ReleaseChanges
from diffsage.parsers.release_overview_parser import parse_overview
from diffsage.services.ai_service import AIService
from diffsage.services.diff_sanitizer import MAX_DIFF_CHARACTERS, REDACTED, redact_text
from diffsage.services.prompt_service import PromptService
from diffsage.services.release_notes_service import markdown_changes

logger = get_logger(__name__)


class ReleaseOverviewService:
    """Asks the AI for the overview paragraph, the only part of the notes it writes.

    It is given the grouped commit list and nothing else (no diff), and its reply never
    changes that list.
    """

    def __init__(
        self,
        prompt_service: PromptService,
        ai_service: AIService,
        max_characters: int = MAX_DIFF_CHARACTERS,
    ) -> None:
        self._prompt_service = prompt_service
        self._ai_service = ai_service
        self._max_characters = max_characters

    def write(
        self,
        changes: ReleaseChanges,
        on_attempt: Callable[[int, int], None] | None = None,
        on_notice: Callable[[str], None] | None = None,
    ) -> str:
        listed = self._safe_list(changes, on_notice)
        prompt = self._prompt_service.build_release_overview_prompt(listed)

        try:
            return parse_overview(self._ai_service.ask(prompt, on_attempt=on_attempt).content)
        except InvalidReleaseOverviewError as error:
            # One more try with the problem spelled out, as for commit messages.
            logger.info("The overview could not be used (%s); asking once more.", error.message)
            prompt = self._prompt_service.build_release_overview_prompt(listed, error.message)

        try:
            return parse_overview(self._ai_service.ask(prompt, on_attempt=on_attempt).content)
        except InvalidReleaseOverviewError as error:
            raise InvalidReleaseOverviewError(
                f"The AI's overview could not be used: {error.message} Run the command again, "
                "or leave out --overview to get the notes without it."
            ) from error

    def _safe_list(self, changes: ReleaseChanges, on_notice: Callable[[str], None] | None) -> str:
        """The commit list as it is sent: secrets redacted, and cut to the size limit."""

        text, redactions = redact_text(markdown_changes(changes))
        notices = []

        if redactions:
            notices.append(
                f"{redactions} value(s) that looked like secrets were replaced with {REDACTED} "
                "in what the AI was sent. They are still in the notes below: check them "
                "before publishing."
            )

        if len(text) > self._max_characters:
            # The most important sections come first, so the end is what can be missed.
            text = text[: self._max_characters].rsplit("\n", 1)[0]
            notices.append(
                "The commit list was too long to send in full, so the overview may miss some "
                "changes. To send more, raise the limit: "
                "diffsage config set max_diff_characters <characters>"
            )

        logger.debug("Commit list sent to the AI: %s characters, no diff.", f"{len(text):,}")

        for notice in notices:
            logger.info("Release overview: %s", notice)

            if on_notice is not None:
                on_notice(notice)

        return text
