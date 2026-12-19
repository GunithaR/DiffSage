"""check_commit_message: strict rules for messages written by people (the commit-msg hook),
unlike CommitMessageParser.parse, which tidies AI replies."""

import pytest

from diffsage.exceptions import CommitMessageCheckError
from diffsage.models.commit_policy import CommitPolicy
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


# The repository's [commit] rules


def policy(**rules) -> CommitPolicy:
    return CommitPolicy(**rules)


def problem(text: str, rules: CommitPolicy) -> str:
    with pytest.raises(CommitMessageCheckError) as error:
        check_commit_message(text, rules)
    return error.value.message


@pytest.mark.parametrize(
    ("rules", "text", "expected"),
    [
        (
            policy(types=("feat", "fix", "hotfix")),
            "chore: tidy\n",
            "'chore' is not an allowed commit type. Use one of: feat, fix, hotfix.",
        ),
        (
            policy(scopes=("cart", "api")),
            "fix(ui): align button\n",
            "'ui' is not an allowed scope. Use one of: cart, api.",
        ),
        (
            policy(scope_required=True),
            "fix: align button\n",
            "A scope is required, as in 'fix(<scope>): align button'.",
        ),
        (
            policy(max_subject_length=20),
            "fix: align the checkout button\n",
            "The first line is 30 characters long; the limit is 20.",
        ),
        (policy(body_required=True), "fix: align button\n", "A body is required"),
        (
            policy(allow_breaking=False),
            "feat!: drop the v1 API\n",
            "Breaking changes are not allowed in this repository.",
        ),
        (
            policy(allow_breaking=False),
            "feat: drop v1\n\nBREAKING CHANGE: v1 is gone\n",
            "Breaking changes are not allowed in this repository.",
        ),
        (
            policy(breaking_needs_footer=True),
            "feat!: drop the v1 API\n",
            "A breaking change needs a line in the body saying what breaks",
        ),
        (
            policy(ticket_pattern="SHOP-[0-9]+", ticket_required=True),
            "fix: align button\n",
            "Mention the ticket, matching 'SHOP-[0-9]+'.",
        ),
    ],
)
def test_each_rule(rules, text, expected) -> None:
    assert expected in problem(text, rules)


@pytest.mark.parametrize(
    ("rules", "text"),
    [
        (policy(types=("feat", "hotfix")), "hotfix: patch prices\n"),
        (policy(scopes=("cart",)), "fix(cart): round totals\n"),
        (policy(scopes=("cart",)), "fix: no scope is fine unless required\n"),
        (policy(max_subject_length=20), "fix: exactly twenty\n"),
        (policy(body_required=True), "fix: round totals\n\n- Use cents.\n"),
        (policy(breaking_needs_footer=True), "feat!: drop v1\n\nBREAKING CHANGE: v1 is gone\n"),
        (policy(breaking_needs_footer=True), "feat!: drop v1\n\nBREAKING-CHANGE: v1 is gone\n"),
        (policy(ticket_pattern="SHOP-[0-9]+", ticket_required=True), "fix: SHOP-42 totals\n"),
        (
            policy(ticket_pattern="SHOP-[0-9]+", ticket_required=True),
            "fix: round totals\n\nRefs: SHOP-42\n",
        ),
        # The pattern alone, without ticket_required, asks for nothing.
        (policy(ticket_pattern="SHOP-[0-9]+"), "fix: round totals\n"),
        # Messages Git writes pass whatever the rules say.
        (policy(scope_required=True, body_required=True), "Merge branch 'feature/x'\n"),
    ],
)
def test_messages_that_follow_the_rules(rules, text) -> None:
    assert check_commit_message(text, rules).message is not None or text.startswith("Merge")


def test_every_broken_rule_is_reported_at_once_with_where_the_rules_are() -> None:
    rules = policy(
        scope_required=True,
        max_subject_length=20,
        ticket_pattern="SHOP-[0-9]+",
        ticket_required=True,
        source=".diffsage.toml",
    )

    message = problem("fix: align the checkout button\n", rules)

    assert message == (
        "A scope is required, as in 'fix(<scope>): align the checkout button'. "
        "The first line is 30 characters long; the limit is 20. "
        "Mention the ticket, matching 'SHOP-[0-9]+'. (rules from .diffsage.toml)"
    )


def test_comment_lines_do_not_count_for_the_ticket() -> None:
    rules = policy(ticket_pattern="SHOP-[0-9]+", ticket_required=True)

    assert "Mention the ticket" in problem("fix: totals\n\n# SHOP-42 in a comment\n", rules)
