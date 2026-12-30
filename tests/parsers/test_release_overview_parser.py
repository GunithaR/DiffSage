import pytest

from diffsage.exceptions import InvalidReleaseOverviewError
from diffsage.parsers.release_overview_parser import MAX_WORDS, parse_overview

TEXT = "Git hooks draft the message. The ask command is gone."


@pytest.mark.parametrize(
    "reply",
    [
        TEXT,
        f"\n{TEXT}\n\n",
        f"```markdown\n{TEXT}\n```",
        f"## Overview\n\n{TEXT}",
        f"**Overview:**\n{TEXT}",
        f"Here is the overview:\n\n{TEXT}",
        "Git hooks draft the message.\nThe ask command is gone.",
    ],
)
def test_the_paragraph_is_found(reply) -> None:
    assert parse_overview(reply) == TEXT


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        ("", "empty"),
        ("## Overview\n", "empty"),
        (f"{TEXT}\n- a feature", "no headings, lists or tables"),
        (f"{TEXT}\n\n## Features\n\nMore.", "no headings, lists or tables"),
        (f"{TEXT}\n\nMore text.", "one paragraph"),
        ("word " * (MAX_WORDS + 1), "words long"),
    ],
)
def test_anything_but_one_paragraph_is_refused(reply, problem) -> None:
    with pytest.raises(InvalidReleaseOverviewError, match=problem):
        parse_overview(reply)
