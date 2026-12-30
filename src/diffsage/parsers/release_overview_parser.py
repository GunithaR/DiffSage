import re

from diffsage.exceptions import InvalidReleaseOverviewError

# More than this is no longer an overview (the prompt asks for at most 80).
MAX_WORDS = 150

_FENCE = re.compile(r"^\s*```")
# "## Overview", "**Overview**", "Overview:": DiffSage writes the heading itself.
_TITLE = re.compile(r"^[#*\s]*(?:release\s+)?overview[*:\s]*$", re.IGNORECASE)
# "Here is the overview:" before the paragraph.
_PREAMBLE = re.compile(r"^(?:here(?:'s| is)|sure)\b.*:$", re.IGNORECASE)
_NOT_PROSE = re.compile(r"^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)]\s|>|\|)")


def parse_overview(reply: str) -> str:
    """The one paragraph of an AI reply. Anything more, such as a list or its own
    sections, is refused: the rest of the notes come from the commits alone."""

    lines = [line.strip() for line in reply.splitlines() if not _FENCE.match(line)]

    while lines and (not lines[0] or _TITLE.match(lines[0]) or _PREAMBLE.match(lines[0])):
        lines.pop(0)

    text = "\n".join(lines).strip()

    if not text:
        raise InvalidReleaseOverviewError("The overview is empty.")

    if any(_NOT_PROSE.match(line) for line in lines):
        raise InvalidReleaseOverviewError(
            "The overview must be plain sentences, with no headings, lists or tables."
        )

    if "\n\n" in text:
        raise InvalidReleaseOverviewError("The overview must be one paragraph.")

    words = text.split()

    if len(words) > MAX_WORDS:
        raise InvalidReleaseOverviewError(
            f"The overview is {len(words)} words long; the limit is {MAX_WORDS}."
        )

    return " ".join(words)
