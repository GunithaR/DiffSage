"""The Markdown report of `diffsage check-commits --summary`: a GitHub Actions job
summary, and the body of the pull request comment the action keeps up to date."""

from diffsage.models.commit_check import CheckedCommit, all_follow, some_break

# Finds the action's own comment on a pull request, to update it instead of adding one.
REPORT_MARKER = "<!-- diffsage-commit-check -->"
DIFFSAGE_URL = "https://github.com/GunithaR/DiffSage"


def _cell(text: str) -> str:
    """Text safe inside a Markdown table cell: one line, no column breaks."""

    return " ".join(text.split()).replace("|", "\\|")


def _row(commit: CheckedCommit) -> str:
    return f"| `{commit.short_hash}` | {_cell(commit.subject)} | {_cell(commit.problem or '')} |"


def markdown_report(revision_range: str, commits: list[CheckedCommit], rules: str | None) -> str:
    failed = [commit for commit in commits if commit.problem is not None]
    source = f"`{rules}`" if rules else "Conventional Commits"
    lines = [REPORT_MARKER]

    if not commits:
        lines.append(f"### ✓ No commits to check in `{revision_range}`")
    elif not failed:
        lines.append(f"### ✓ {all_follow(len(commits))} the commit rules")
    else:
        lines += [
            f"### ✗ {some_break(len(failed), len(commits))} the commit rules",
            "",
            "| Commit | Message | What to fix |",
            "|--------|---------|-------------|",
            *(_row(commit) for commit in failed),
            "",
            "Reword them with `git rebase -i` (mark each as `reword`), then push with "
            "`git push --force-with-lease`.",
        ]

    lines += ["", f"Rules: {source}. Checked by [DiffSage]({DIFFSAGE_URL}), without AI."]

    return "\n".join(lines) + "\n"
