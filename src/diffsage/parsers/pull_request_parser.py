import json
from typing import Any

from diffsage.exceptions import InvalidPullRequestDraftError
from diffsage.models.pull_request import PullRequestDraft

_TEXT_FIELDS = ("title", "summary", "why")
_LIST_FIELDS = ("changes", "testing", "risks", "reviewer_focus", "breaking_changes")

# JSON Schema of a pull request draft, sent to providers that can enforce it.
PULL_REQUEST_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        **{name: {"type": "string"} for name in _TEXT_FIELDS},
        **{name: {"type": "array", "items": {"type": "string"}} for name in _LIST_FIELDS},
    },
    "required": [*_TEXT_FIELDS, *_LIST_FIELDS],
}


def _load_json(content: str) -> Any:
    """Parse the reply as JSON, falling back to the first JSON object inside it.

    Providers with a JSON mode return bare JSON. Others (and edits) may wrap it in a
    ```json code fence or add a sentence before or after it; the fallback decodes the
    first complete object from each "{" in turn, so braces or fences inside string
    values cannot cut it short.
    """

    try:
        return json.loads(content)
    except json.JSONDecodeError as error:
        decoder = json.JSONDecoder()
        start = content.find("{")

        while start != -1:
            try:
                data, _end = decoder.raw_decode(content, start)
                return data
            except json.JSONDecodeError:
                start = content.find("{", start + 1)

        raise InvalidPullRequestDraftError("The pull request draft is not valid JSON.") from error


# A draft written by filling in the repository's own pull request template.
TEMPLATED_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
    "required": ["title", "body"],
}


def _parse_templated(data: dict[str, Any]) -> PullRequestDraft:
    for name in ("title", "body"):
        if not isinstance(data[name], str) or not data[name].strip():
            raise InvalidPullRequestDraftError(f"Pull request {name} must be non-empty text.")

    return PullRequestDraft(title=data["title"], summary="", why="", body=data["body"])


class PullRequestParser:
    def parse(self, content: str) -> PullRequestDraft:
        data = _load_json(content)

        if not isinstance(data, dict):
            raise InvalidPullRequestDraftError("The pull request draft must be a JSON object.")

        if set(data) == set(TEMPLATED_DRAFT_SCHEMA["required"]):
            return _parse_templated(data)

        required = PULL_REQUEST_DRAFT_SCHEMA["required"]
        missing = [name for name in required if name not in data]
        unexpected = [name for name in data if name not in required]

        if missing or unexpected:
            problems = []

            if missing:
                problems.append("missing " + ", ".join(missing))

            if unexpected:
                problems.append("unexpected " + ", ".join(unexpected))

            raise InvalidPullRequestDraftError(
                f"The pull request draft has invalid fields: {'; '.join(problems)}."
            )

        if not isinstance(data["title"], str):
            raise InvalidPullRequestDraftError("Pull request title must be a string.")

        if not isinstance(data["summary"], str):
            raise InvalidPullRequestDraftError("Pull request summary must be a string.")

        if not isinstance(data["why"], str):
            raise InvalidPullRequestDraftError("Pull request why field must be a string.")

        for field in _LIST_FIELDS:
            if not isinstance(data[field], list):
                raise InvalidPullRequestDraftError(f"Pull request {field} field must be a list.")

            if not all(isinstance(item, str) for item in data[field]):
                raise InvalidPullRequestDraftError(
                    f"Pull request {field} must contain only strings."
                )

        return PullRequestDraft(
            title=data["title"],
            summary=data["summary"],
            why=data["why"],
            changes=data["changes"],
            testing=data["testing"],
            risks=data["risks"],
            reviewer_focus=data["reviewer_focus"],
            breaking_changes=data["breaking_changes"],
        )


EDITED_TITLE_PREFIX = "# "


def to_editable(title: str, body: str) -> str:
    """The text a person edits: the title as a top heading, then the body exactly as it
    is posted to GitHub."""

    return f"{EDITED_TITLE_PREFIX}{title}\n\n{body.strip()}\n"


def parse_edited(text: str) -> PullRequestDraft:
    """Read back what to_editable() gave a person to edit.

    The first line that is not blank is the title, written as "# <title>"; everything
    after it is the body, kept as written (headings, lists and HTML comments included).
    """

    lines = text.splitlines()

    while lines and not lines[0].strip():
        lines.pop(0)

    if not lines or not lines[0].startswith(EDITED_TITLE_PREFIX):
        raise InvalidPullRequestDraftError(
            "The first line must be the pull request title, written as '# <title>'."
        )

    title = lines[0].removeprefix(EDITED_TITLE_PREFIX).strip()
    body = "\n".join(lines[1:]).strip()

    if not title:
        raise InvalidPullRequestDraftError("The pull request title is empty.")

    if not body:
        raise InvalidPullRequestDraftError(
            "The pull request body is empty: write it below the title line."
        )

    return PullRequestDraft(title=title, summary="", why="", body=body)
