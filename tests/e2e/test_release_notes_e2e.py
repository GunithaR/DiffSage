"""`diffsage release-notes`: the commits between two tags, grouped with no AI."""

import pytest
from typer.testing import CliRunner

from diffsage.cli import app
from diffsage.exit_codes import ExitCode
from tests.helpers import run_git

runner = CliRunner()


@pytest.fixture
def repo(git_repo):
    run_git(["tag", "v1.0.0"], git_repo)
    return git_repo


def commit(repo, message: str) -> str:
    run_git(["commit", "--allow-empty", "-m", message], repo)
    return run_git(["rev-parse", "HEAD"], repo).stdout.strip()


def notes(revision_range: str = "v1.0.0..HEAD"):
    result = runner.invoke(app, ["release-notes", revision_range])
    assert result.exit_code == 0, result.output
    return result


def test_commits_are_grouped_by_type_with_breaking_changes_first(repo) -> None:
    chore = commit(repo, "chore: tidy")
    fix = commit(repo, "fix(cart): round totals")
    feature = commit(repo, "feat: add checkout")
    breaking = commit(repo, "refactor(api)!: drop v1")

    assert notes().stdout == (
        f"## Breaking changes\n\n- **api:** drop v1 ({breaking[:7]})\n\n"
        f"## Features\n\n- add checkout ({feature[:7]})\n\n"
        f"## Fixes\n\n- **cart:** round totals ({fix[:7]})\n\n"
        f"## Maintenance\n\n- tidy ({chore[:7]})\n"
    )


def test_only_the_commits_in_the_range_are_listed(repo) -> None:
    commit(repo, "feat: in this release")
    run_git(["tag", "v1.1.0"], repo)
    commit(repo, "feat: in the next one")

    output = notes("v1.0.0..v1.1.0").stdout

    assert "in this release" in output
    assert "in the next one" not in output
    assert "Initial Commit" not in output


def test_a_breaking_change_footer_says_what_breaks(repo) -> None:
    done = commit(
        repo,
        "feat(cli): new flags\n\nText.\n\nBREAKING CHANGE: --old is gone,\nuse --new.\nRefs: #7",
    )

    assert notes().stdout == (
        f"## Breaking changes\n\n- **cli:** new flags ({done[:7]})\n  --old is gone, use --new.\n"
    )


def test_changes_to_one_scope_are_listed_together(repo) -> None:
    for message in ("feat(a): one", "feat(b): two", "feat(a): three"):
        commit(repo, message)

    output = notes().stdout.split("## Features")[1]

    assert output.index("one") < output.index("three") < output.index("two")


def test_messages_without_a_known_type_are_kept_as_written(repo) -> None:
    commit(repo, "updated stuff")
    commit(repo, "Note: not a type")

    output = notes().stdout

    assert "## Other changes\n\n- updated stuff (" in output
    assert "- Note: not a type (" in output


def test_a_teams_own_type_gets_its_own_section(repo) -> None:
    (repo / ".diffsage.toml").write_text('[commit]\ntypes = ["feat", "hot-fix"]\n')
    commit(repo, "hot-fix: stop the leak")
    commit(repo, "docs: a standard type the team no longer allows")

    output = notes().stdout

    assert "## Hot fix\n\n- stop the leak (" in output
    assert "## Documentation\n\n- a standard type" in output


def test_merge_commits_are_left_out_and_counted(repo) -> None:
    run_git(["switch", "-c", "feature/x"], repo)
    commit(repo, "feat: add x")
    run_git(["switch", "main"], repo)
    run_git(["merge", "--no-ff", "feature/x"], repo)

    result = notes()

    assert "Merge" not in result.stdout
    assert "add x" in result.stdout
    assert "Left out: 1 merge commit." in result.stderr


def test_a_commit_and_its_revert_cancel_out(repo) -> None:
    commit(repo, "feat: stays")
    undone = commit(repo, "feat: undone")
    commit(repo, f'Revert "feat: undone"\n\nThis reverts commit {undone}.')

    result = notes()

    assert "stays" in result.stdout
    assert "undone" not in result.stdout
    assert "2 commits that undo each other" in result.stderr


def test_a_reverted_revert_brings_the_change_back(repo) -> None:
    feature = commit(repo, "feat: back again")
    revert = commit(repo, f'Revert "feat: back again"\n\nThis reverts commit {feature}.')
    commit(repo, f"revert: the revert\n\nThis reverts commit {revert}.")

    assert notes().stdout == f"## Features\n\n- back again ({feature[:7]})\n"


def test_reverting_something_from_an_earlier_release_is_reported(repo) -> None:
    earlier = run_git(["rev-parse", "v1.0.0"], repo).stdout.strip()
    done = commit(repo, f'Revert "feat: old idea"\n\nThis reverts commit {earlier}.')

    assert notes().stdout == f"## Reverts\n\n- feat: old idea ({done[:7]})\n"


def test_a_range_where_everything_was_undone_gives_no_notes(repo) -> None:
    undone = commit(repo, "feat: undone")
    commit(repo, f"revert: undone\n\nThis reverts commit {undone}.")

    assert notes().stdout == ""


@pytest.mark.parametrize(
    ("revision_range", "exit_code", "message"),
    [
        ("v1.0.0", ExitCode.USAGE, "is not a commit range"),
        ("v1.0.0..v9.9.9", ExitCode.GIT, "Cannot read the commits"),
        ("HEAD..v1.0.0", ExitCode.GIT, "Put the older release first"),
    ],
)
def test_a_wrong_range_is_explained(repo, revision_range, exit_code, message) -> None:
    commit(repo, "feat: one")

    result = runner.invoke(app, ["release-notes", revision_range])

    assert result.exit_code == exit_code
    assert message in " ".join(result.output.split())


@pytest.mark.usefixtures("repo")
def test_an_error_is_not_written_into_the_saved_notes() -> None:
    result = runner.invoke(app, ["release-notes", "v1.0.0..v9.9.9"])

    assert result.stdout == ""
    assert "Cannot read the commits" in " ".join(result.stderr.split())


OVERVIEW = "Checkout is now part of the shop."


def with_overview(*options: str):
    return runner.invoke(app, ["release-notes", "v1.0.0..HEAD", "--overview", *options])


def test_the_overview_comes_first_and_the_sections_stay_the_same(repo, fake_provider) -> None:
    commit(repo, "feat: add checkout")
    fake_provider.queue(OVERVIEW)

    result = with_overview()

    assert result.exit_code == 0, result.output
    assert result.stdout == f"## Overview\n\n{OVERVIEW}\n\n{notes().stdout}"
    assert "✓ The AI wrote the overview: check it before publishing." in result.stderr
    assert len(fake_provider.requests) == 1


def test_the_ai_is_sent_the_commit_list_and_no_code(repo, fake_provider) -> None:
    (repo / "shop.py").write_text("price = 'only in the code'\n")
    run_git(["add", "shop.py"], repo)
    commit(repo, "feat: add checkout\n\nBody text.\n\nBREAKING CHANGE: carts are emptied")
    fake_provider.queue(OVERVIEW)

    with_overview()

    prompt = fake_provider.prompts[0]
    assert "add checkout" in prompt
    assert "carts are emptied" in prompt
    assert "only in the code" not in prompt
    assert "Body text." not in prompt


@pytest.mark.usefixtures("fake_provider")
def test_without_overview_the_ai_is_not_used(repo) -> None:
    commit(repo, "feat: one")

    # FakeProvider fails any request that has no queued reply.
    assert "Overview" not in notes().stdout


def test_a_key_in_a_commit_message_is_not_sent(repo, fake_provider) -> None:
    key = "ghp_" + "a1B2" * 10
    commit(repo, f"fix: remove {key}")
    fake_provider.queue(OVERVIEW)

    result = with_overview()

    assert key not in fake_provider.prompts[0]
    assert "[REDACTED]" in fake_provider.prompts[0]
    assert "1 value(s) that looked like secrets" in " ".join(result.stderr.split())


def test_a_long_commit_list_is_cut_and_said_so(repo, fake_provider, monkeypatch) -> None:
    monkeypatch.setenv("DIFFSAGE_MAX_DIFF_CHARACTERS", "1000")
    for number in range(15):
        commit(repo, f"feat: change number {number} {'x' * 80}")
    fake_provider.queue(OVERVIEW)

    result = with_overview()

    assert "change number 0 " in fake_provider.prompts[0]
    assert "change number 14 " not in fake_provider.prompts[0]
    assert "change number 14 " in result.stdout
    assert "may miss some changes" in " ".join(result.stderr.split())


def test_an_unusable_overview_is_asked_for_once_more(repo, fake_provider) -> None:
    commit(repo, "feat: add checkout")
    fake_provider.queue("- a list\n- of things", OVERVIEW)

    result = with_overview()

    assert result.exit_code == 0, result.output
    assert OVERVIEW in result.stdout
    assert "a list" not in result.stdout
    assert "no headings, lists or tables" in fake_provider.prompts[1]


def test_two_unusable_overviews_are_an_error(repo, fake_provider) -> None:
    commit(repo, "feat: add checkout")
    fake_provider.queue("- a list", "- a list")

    result = with_overview()

    assert result.exit_code == ExitCode.AI_OUTPUT
    assert result.stdout == ""
    assert "leave out --overview" in " ".join(result.stderr.split())


def test_nothing_is_asked_when_every_commit_was_undone(repo, fake_provider) -> None:
    undone = commit(repo, "feat: undone")
    commit(repo, f"revert: undone\n\nThis reverts commit {undone}.")

    result = with_overview()

    assert result.exit_code == 0
    assert result.stdout == ""
    assert fake_provider.requests == []


def test_overview_without_a_key_fails_with_the_credentials_code(repo) -> None:
    commit(repo, "feat: one")

    assert with_overview().exit_code == ExitCode.CREDENTIALS


def test_the_model_can_be_chosen_for_one_run(repo, fake_provider) -> None:
    commit(repo, "feat: one")
    fake_provider.queue(OVERVIEW)

    with_overview("--model", "other-model")

    assert fake_provider.requests[0].model == "other-model"


def test_ai_options_without_overview_are_refused(repo) -> None:
    commit(repo, "feat: one")

    result = runner.invoke(app, ["release-notes", "v1.0.0..HEAD", "--model", "x"])

    assert result.exit_code == ExitCode.USAGE
    assert "--model is only used with --overview." in result.stderr


def commit_file(repo, name: str, content: str, message: str) -> None:
    (repo / name).write_text(content, encoding="utf-8")
    run_git(["add", name], repo)
    commit(repo, message)


def test_highlights_are_the_scopes_with_the_most_features(repo) -> None:
    for message in (
        "feat(ui): add dark mode",
        "feat(cart): add a cart",
        "feat(cart): keep it for a week",
        "feat(cart): share it",
        "feat: add search",
        "fix(cart): round totals",
    ):
        commit(repo, message)

    assert notes().stdout.startswith(
        "## Highlights\n\n"
        "- **cart:** add a cart (and 2 more)\n"
        "- **ui:** add dark mode\n"
        "- add search\n\n"
        "## Features\n"
    )


def test_at_most_five_highlights(repo) -> None:
    for number in range(7):
        commit(repo, f"feat(topic{number}): add {number}")

    part = notes().stdout.split("## Features")[0]

    assert part.count("\n- ") == 5
    assert "topic0" in part
    assert "topic5" not in part


@pytest.mark.parametrize(
    "messages",
    [
        ["fix: one", "fix: two"],
        ["feat(a): one", "feat(b): two"],
        ["feat(a): one", "feat(a): two"],
    ],
)
def test_no_highlights_when_they_would_only_repeat_the_features(repo, messages) -> None:
    for message in messages:
        commit(repo, message)

    assert "Highlights" not in notes().stdout


def test_compatibility_says_what_the_new_release_needs(repo) -> None:
    commit_file(repo, "pyproject.toml", '[project]\nrequires-python = ">=3.12"\n', "feat: one")
    # Only what is committed counts, not the file as it is on disk.
    (repo / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.99"\n')

    assert notes().stdout.endswith("## Compatibility\n\nRequires Python 3.12 or newer.\n")


def test_a_changed_requirement_is_pointed_out(repo) -> None:
    commit_file(repo, "package.json", '{"engines": {"node": ">=18"}}', "feat: one")
    run_git(["tag", "v1.1.0"], repo)
    commit_file(repo, "package.json", '{"engines": {"node": ">=20 <25"}}', "feat: two")

    assert notes("v1.1.0..").stdout.endswith(
        "Requires Node.js 20 or newer, before 25 (previously Node.js 18 or newer).\n"
    )


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("pyproject.toml", "not toml ["),
        ("pyproject.toml", "[tool.ruff]\n"),
        ("package.json", "[]"),
        ("package.json", '{"engines": {"node": 20}}'),
        ("README.md", "text"),
    ],
)
def test_no_compatibility_when_the_project_does_not_say(repo, name, content) -> None:
    commit_file(repo, name, content, "feat: one")

    assert "Compatibility" not in notes().stdout


def test_an_unusual_requirement_is_shown_as_written(repo) -> None:
    commit_file(repo, "package.json", '{"engines": {"node": "^18 || ^20"}}', "feat: one")

    assert "Requires Node.js ^18 || ^20.\n" in notes().stdout


def test_every_part_in_the_release_format(repo, fake_provider) -> None:
    commit_file(repo, "pyproject.toml", '[project]\nrequires-python = ">=3.12"\n', "feat(a): one")
    commit(repo, "feat(a): two")
    commit(repo, "feat(b)!: three")
    commit(repo, "feat(c): four")
    fake_provider.queue(OVERVIEW)

    output = with_overview("--title", "Shop v1.1.0:\n checkout").stdout

    assert [line for line in output.splitlines() if line.startswith("#")] == [
        "# Shop v1.1.0: checkout",
        "## Overview",
        "## Highlights",
        "## Breaking changes",
        "## Features",
        "## Compatibility",
    ]
