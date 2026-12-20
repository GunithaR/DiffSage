"""The AI draft follows the repository's [commit] rules: they are in the prompt, the draft
goes through the same check as a message written by a person, and the ticket comes from
the branch name."""

from unittest.mock import Mock

import pytest

from diffsage.models.commit_policy import CommitPolicy
from diffsage.models.git import CommitContext
from diffsage.models.provider import ProviderResponse
from diffsage.parsers.commit_message_parser import CommitMessageParser, check_commit_message
from diffsage.services.commit_service import CommitService
from diffsage.services.prompt_service import PromptService

TICKET_RULES = CommitPolicy(ticket_pattern="SHOP-[0-9]+", ticket_required=True)


def reply(text: str) -> ProviderResponse:
    return ProviderResponse(
        content=text,
        provider="fake",
        model="fake",
        input_tokens=0,
        output_tokens=0,
        finish_reason="STOP",
        latency_ms=0,
    )


def service(policy: CommitPolicy, *replies: str, branch: str = "main"):
    git_client = Mock()
    git_client.staged_diff.return_value = "diff --git a/cart.py b/cart.py\n+x\n"
    git_service = Mock()
    git_service.build_commit_context.return_value = CommitContext(
        branch=branch, staged_diff="diff --git a/cart.py b/cart.py\n+x\n", recent_commits=[]
    )
    ai = Mock()
    ai.ask.side_effect = [reply(text) for text in replies]
    return CommitService(git_client, git_service, PromptService(), ai, policy=policy), ai


def prompts(ai: Mock) -> list[str]:
    return [call.args[0] for call in ai.ask.call_args_list]


# The prompt


def context(branch: str = "main") -> CommitContext:
    return CommitContext(branch=branch, staged_diff="+x\n", recent_commits=[])


def test_without_rules_the_prompt_is_unchanged() -> None:
    prompt = PromptService().build_commit_prompt(context())

    assert "Repository Rules" not in prompt


def test_every_rule_is_in_the_prompt() -> None:
    policy = CommitPolicy(
        types=("feat", "fix", "hot-fix"),
        scopes=("cart", "api"),
        scope_required=True,
        max_subject_length=50,
        body_required=True,
        breaking_needs_footer=True,
    )

    prompt = PromptService().build_commit_prompt(context(), policy=policy, ticket="SHOP-42")

    rules = prompt.split("Repository Rules (these override the requirements above):\n", 1)[1]
    assert "- Use exactly one of these types: feat, fix, hot-fix." in prompt
    assert rules.split("\n\n", 1)[0].splitlines() == [
        "- Use only these scopes: cart, api.",
        "- Always include a scope.",
        "- The first line must be at most 50 characters.",
        "- Always include a body, even for simple changes.",
        "- If the change is breaking, end the body with a line 'BREAKING CHANGE: <what breaks>'.",
        "- Mention the ticket SHOP-42 at the end of the first line.",
    ]


def test_no_breaking_changes_in_the_prompt() -> None:
    prompt = PromptService().build_commit_prompt(
        context(), policy=CommitPolicy(allow_breaking=False)
    )

    assert "- Never mark the change as breaking (no '!', no BREAKING CHANGE)." in prompt


# Reading the reply


def test_the_team_s_own_types_are_accepted() -> None:
    policy = CommitPolicy(types=("feat", "hot-fix"))

    message = CommitMessageParser.parse("Here you go:\nhot-fix(cart): round totals", policy)

    assert message.header == "hot-fix(cart): round totals"
    assert check_commit_message("hot-fix(cart): round totals\n", policy).message is not None


# Checking the draft


def test_a_draft_that_follows_the_rules_needs_one_request() -> None:
    commits, ai = service(CommitPolicy(scopes=("cart",)), "fix(cart): round totals")

    assert commits.generate_commit_message() == "fix(cart): round totals"
    assert ai.ask.call_count == 1


def test_a_draft_that_breaks_the_rules_is_asked_for_again() -> None:
    commits, ai = service(
        CommitPolicy(scopes=("cart",)), "fix(ui): round totals", "fix(cart): round totals"
    )

    assert commits.generate_commit_message() == "fix(cart): round totals"
    first, second = prompts(ai)
    assert "previous message" not in first
    assert (
        "Your previous message could not be used: 'ui' is not an allowed scope. "
        "Use one of: cart. Write it again and follow every rule."
    ) in second


def test_a_draft_still_broken_is_returned_with_a_notice() -> None:
    commits, ai = service(CommitPolicy(scopes=("cart",)), "fix(ui): a", "fix(ui): b")
    notices: list[str] = []

    assert commits.generate_commit_message(on_notice=notices.append) == "fix(ui): b"
    assert ai.ask.call_count == 2
    assert notices == [
        "The draft still breaks the rules: 'ui' is not an allowed scope. Use one of: cart."
    ]


@pytest.mark.parametrize("policy", [CommitPolicy(), CommitPolicy(scopes=("cart",))])
def test_a_made_up_type_is_asked_for_again(policy) -> None:
    """Regression: a draft typed "release" was dropped with no second try, so the hook
    opened an empty editor; the allowed types were not even in the prompt."""

    commits, ai = service(policy, "release: bump the version", "chore: bump the version")

    assert commits.generate_commit_message() == "chore: bump the version"
    first, second = prompts(ai)
    assert "Use exactly one of these types: " in first
    assert "Your previous message could not be used: 'release' is not a" in second


def test_an_unreadable_reply_twice_is_left_to_the_command() -> None:
    """Asked once more; still unusable, the command reports it as before."""

    commits, ai = service(CommitPolicy(), "Sure! I changed things.", "Sure again.")

    assert commits.generate_commit_message() == "Sure again."
    assert ai.ask.call_count == 2


# The ticket


def test_the_ticket_comes_from_the_branch_name() -> None:
    commits, ai = service(
        TICKET_RULES, "fix(cart): round totals SHOP-42", branch="feature/SHOP-42-totals"
    )

    assert commits.generate_commit_message() == "fix(cart): round totals SHOP-42"
    assert "- Mention the ticket SHOP-42 at the end of the first line." in prompts(ai)[0]


def test_a_ticket_the_ai_left_out_is_added_without_asking_again() -> None:
    commits, ai = service(TICKET_RULES, "fix(cart): round totals", branch="SHOP-7-fix")

    assert commits.generate_commit_message() == "fix(cart): round totals\n\nRefs: SHOP-7"
    assert ai.ask.call_count == 1


def test_a_branch_without_a_ticket_gets_a_notice() -> None:
    commits, _ = service(TICKET_RULES, "fix(cart): round totals", "fix(cart): round totals")
    notices: list[str] = []

    commits.generate_commit_message(on_notice=notices.append)

    assert notices[0] == (
        "No ticket matching 'SHOP-[0-9]+' in the branch name 'main': add the ticket to the "
        "message before committing."
    )


@pytest.mark.parametrize("policy", [CommitPolicy(), CommitPolicy(ticket_pattern="SHOP-[0-9]+")])
def test_no_ticket_is_looked_for_unless_required(policy) -> None:
    commits, ai = service(policy, "fix: round totals", branch="SHOP-7-fix")

    assert commits.generate_commit_message() == "fix: round totals"
    assert "ticket" not in prompts(ai)[0].lower()
