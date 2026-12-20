import json
from dataclasses import fields

import pytest

from diffsage.exceptions import InvalidPullRequestDraftError
from diffsage.models.pull_request import PullRequestDraft
from diffsage.parsers.pull_request_parser import (
    PULL_REQUEST_DRAFT_SCHEMA,
    PullRequestParser,
    parse_edited,
    to_editable,
)


def test_parse_valid_pull_request_response() -> None:
    content = json.dumps(
        {
            "title": "Add pull request generation",
            "summary": "Adds Git-first pull request generation.",
            "why": "Provides structured reviewer-facing pull request content.",
            "changes": [
                "Add pull request context collection.",
                "Add deterministic pull request analysis.",
            ],
            "testing": [
                "Added unit tests for pull request analysis.",
            ],
            "risks": [
                "Changes affect pull request generation workflow.",
            ],
            "reviewer_focus": [
                "Review pull request analysis and generation.",
            ],
            "breaking_changes": [],
        }
    )

    parser = PullRequestParser()

    draft = parser.parse(content)

    assert draft.title == "Add pull request generation"
    assert draft.summary == "Adds Git-first pull request generation."
    assert draft.why == ("Provides structured reviewer-facing pull request content.")
    assert draft.changes == [
        "Add pull request context collection.",
        "Add deterministic pull request analysis.",
    ]
    assert draft.testing == [
        "Added unit tests for pull request analysis.",
    ]
    assert draft.risks == [
        "Changes affect pull request generation workflow.",
    ]
    assert draft.reviewer_focus == [
        "Review pull request analysis and generation.",
    ]
    assert draft.breaking_changes == []


def test_parse_invalid_json_raises_error() -> None:
    parser = PullRequestParser()

    with pytest.raises(InvalidPullRequestDraftError):
        parser.parse("not valid json")


def test_parse_non_object_json_raises_error() -> None:
    parser = PullRequestParser()

    with pytest.raises(InvalidPullRequestDraftError):
        parser.parse("[]")


def test_parse_missing_required_field_raises_error() -> None:
    content = json.dumps(
        {
            "title": "Add feature",
            "summary": "Summary",
            "why": "Why",
            "changes": [],
            "testing": [],
            "risks": [],
            "reviewer_focus": [],
        }
    )

    parser = PullRequestParser()

    with pytest.raises(InvalidPullRequestDraftError):
        parser.parse(content)


def test_parse_unexpected_field_raises_error() -> None:
    content = json.dumps(
        {
            "title": "Add feature",
            "summary": "Summary",
            "why": "Why",
            "changes": [],
            "testing": [],
            "risks": [],
            "reviewer_focus": [],
            "breaking_changes": [],
            "labels": [],
        }
    )

    parser = PullRequestParser()

    with pytest.raises(InvalidPullRequestDraftError):
        parser.parse(content)


def test_parse_invalid_title_type_raises_error() -> None:
    content = json.dumps(
        {
            "title": 123,
            "summary": "Summary",
            "why": "Why",
            "changes": [],
            "testing": [],
            "risks": [],
            "reviewer_focus": [],
            "breaking_changes": [],
        }
    )

    parser = PullRequestParser()

    with pytest.raises(InvalidPullRequestDraftError):
        parser.parse(content)


def test_parse_invalid_changes_type_raises_error() -> None:
    content = json.dumps(
        {
            "title": "Add feature",
            "summary": "Summary",
            "why": "Why",
            "changes": "Add feature",
            "testing": [],
            "risks": [],
            "reviewer_focus": [],
            "breaking_changes": [],
        }
    )

    parser = PullRequestParser()

    with pytest.raises(InvalidPullRequestDraftError):
        parser.parse(content)


def test_parse_list_with_non_string_item_raises_error() -> None:
    content = json.dumps(
        {
            "title": "Add feature",
            "summary": "Summary",
            "why": "Why",
            "changes": ["Valid change", 123],
            "testing": [],
            "risks": [],
            "reviewer_focus": [],
            "breaking_changes": [],
        }
    )

    parser = PullRequestParser()

    with pytest.raises(InvalidPullRequestDraftError):
        parser.parse(content)


def test_draft_schema_matches_the_draft_model() -> None:
    """The schema sent to the AI and the model the parser builds must not drift apart."""

    # body belongs to templated drafts (TEMPLATED_DRAFT_SCHEMA), not the fixed sections.
    names = [field.name for field in fields(PullRequestDraft) if field.name != "body"]

    assert list(PULL_REQUEST_DRAFT_SCHEMA["properties"]) == names
    assert PULL_REQUEST_DRAFT_SCHEMA["required"] == names


def test_a_draft_that_follows_the_schema_parses() -> None:
    draft = {
        name: "text" if spec["type"] == "string" else ["item"]
        for name, spec in PULL_REQUEST_DRAFT_SCHEMA["properties"].items()
    }

    assert PullRequestParser().parse(json.dumps(draft)).to_dict() == draft


def valid_draft() -> dict:
    return {
        "title": "Add retries",
        "summary": "Retries failed requests.",
        "why": "Rate limits are common on the free tier.",
        "changes": ["Retry 429s with backoff."],
        "testing": ["Unit tests for the retry loop."],
        "risks": [],
        "reviewer_focus": [],
        "breaking_changes": [],
    }


@pytest.mark.parametrize(
    "wrap",
    [
        lambda body: f"```json\n{body}\n```",
        lambda body: f"```\n{body}\n```\n",
        lambda body: f"Here is the pull request draft:\n\n```json\n{body}\n```",
        lambda body: f"Sure! {{see below}}\n{body}\nLet me know if you want changes.",
    ],
    ids=["json-fence", "bare-fence", "preamble-and-fence", "prose-with-stray-brace"],
)
def test_parse_finds_the_draft_inside_fences_and_prose(wrap) -> None:
    """Regression: a reply wrapped in a ```json fence was rejected as invalid JSON."""

    draft = valid_draft()

    parsed = PullRequestParser().parse(wrap(json.dumps(draft, indent=2)))

    assert parsed.to_dict() == draft


def test_parse_keeps_braces_and_fences_inside_string_values() -> None:
    draft = valid_draft()
    draft["summary"] = "Adds `retry()` and a ```python``` example: {attempt} } {"

    parsed = PullRequestParser().parse(f"```json\n{json.dumps(draft)}\n```")

    assert parsed.summary == draft["summary"]


@pytest.mark.parametrize(
    "content",
    ['```json\n{"title": "unterminated"\n```', "No JSON here at all.", "```\n```"],
)
def test_parse_still_rejects_replies_without_a_complete_json_object(content) -> None:
    with pytest.raises(InvalidPullRequestDraftError, match="not valid JSON"):
        PullRequestParser().parse(content)


def test_parse_validates_the_object_found_inside_a_fence() -> None:
    draft = valid_draft()
    del draft["why"]

    with pytest.raises(InvalidPullRequestDraftError, match="invalid fields: missing why"):
        PullRequestParser().parse(f"```json\n{json.dumps(draft)}\n```")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("not json", "The pull request draft is not valid JSON."),
        ("[1, 2]", "The pull request draft must be a JSON object."),
    ],
)
def test_parse_errors_describe_the_draft_not_the_ai(content, message) -> None:
    """The same messages are shown for AI replies and for the user's own edits."""

    with pytest.raises(InvalidPullRequestDraftError) as raised:
        PullRequestParser().parse(content)

    assert raised.value.message == message


def test_parse_reads_a_templated_draft() -> None:
    body = "## What\nAdds retries.\n\n- [ ] Docs updated"

    draft = PullRequestParser().parse(json.dumps({"title": "Add retries", "body": body}))

    assert draft.title == "Add retries"
    assert draft.body == body
    assert draft.to_dict() == {"title": "Add retries", "body": body}


def test_parse_rejects_a_templated_draft_with_an_empty_body() -> None:
    with pytest.raises(InvalidPullRequestDraftError, match="body must be non-empty"):
        PullRequestParser().parse(json.dumps({"title": "Add retries", "body": "  "}))


# A draft edited by a person, as Markdown


def test_an_edited_draft_round_trips() -> None:
    body = "## What does this change?\n<!-- Describe it. -->\nAdds retries.\n\n- [ ] Tests"

    draft = parse_edited(to_editable("Add retries", body))

    assert (draft.title, draft.body) == ("Add retries", body)


def test_blank_lines_before_the_title_are_ignored() -> None:
    draft = parse_edited("\n\n# Add retries  \n\nBody line\n\n")

    assert (draft.title, draft.body) == ("Add retries", "Body line")


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Add retries\n\nBody", "The first line must be the pull request title"),
        ("## Add retries\n\nBody", "The first line must be the pull request title"),
        ("", "The first line must be the pull request title"),
        ("#   \n\nBody", "The pull request title is empty."),
        ("# Add retries\n\n\n", "The pull request body is empty"),
    ],
)
def test_an_edit_that_cannot_be_read_says_why(text, problem) -> None:
    with pytest.raises(InvalidPullRequestDraftError, match=problem.replace(".", r"\.")):
        parse_edited(text)
