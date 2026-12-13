"""check_commit_message: strict rules for messages written by people (the commit-msg hook),
unlike CommitMessageParser.parse, which tidies AI replies."""

import pytest

from diffsage.exceptions import CommitMessageCheckError
from diffsage.parsers.commit_message_parser import check_commit_message

SCISSORS = "# ------------------------ >8 ------------------------"


@pytest.mark.parametrize(
    ("text", "header", "body"),
    [
        ("feat: add retries", "feat: add retries", []),
        (
            "fix(api)!: drop v1\n\nCallers must move to v2.",
            "fix(api)!: drop v1",
            ["Callers must move to v2."],
        ),
        ("Docs: fix typo", "docs: fix typo", []),
        # What a commit-msg hook really receives: Git's comment lines, and with -v the diff.
        ("feat: add a\n\nBody.\n# Please enter the commit message\n#\n", "feat: add a", ["Body."]),
        (f"feat: add a\n\n{SCISSORS}\ndiff --git a/a b/a\n+x", "feat: add a", []),
    ],
)
def test_valid_messages(text, header, body) -> None:
    result = check_commit_message(text)

    assert result.skipped is None
    assert result.message.header == header
    assert result.message.body == body


@pytest.mark.parametrize(
    "text",
    [
        "Merge branch 'main' into feature/x",
        'Revert "feat: add retries"',
        "fixup! feat: add retries",
        "squash! feat: add retries",
        "amend! feat: add retries",
    ],
)
def test_messages_written_by_git_are_accepted_as_written(text) -> None:
    """Otherwise the hook would block every merge and every `git commit --fixup`."""

    result = check_commit_message(text)

    assert result.message is None
    assert "written by Git" in result.skipped


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("", "The commit message is empty."),
        ("# only comments\n#\n", "The commit message is empty."),
        ("added retries", "The first line must look like"),
        ("Here is my message:\nfeat: add retries", "Got: 'Here is my message:'"),
        ("feat:add retries", "Got: 'feat:add retries'"),
        ("feat(): add retries", "Got: 'feat(): add retries'"),
        ("wip: add retries", "'wip' is not a Conventional Commit type."),
        (
            "feat: add retries\nNo blank line.",
            "Leave a blank line between the first line and the body.",
        ),
    ],
)
def test_invalid_messages_say_what_is_wrong(text, problem) -> None:
    """Regression guard: unlike the AI-reply parser, nothing is skipped or repaired."""

    with pytest.raises(CommitMessageCheckError) as raised:
        check_commit_message(text)

    assert problem in raised.value.message
