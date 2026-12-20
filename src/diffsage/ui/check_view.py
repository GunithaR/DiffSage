from diffsage.models.commit_check import CheckedCommit, all_follow, some_break
from diffsage.ui.base import BaseView


class CheckView(BaseView):
    def show_comment(self, number: int, done: str) -> None:
        if done != "none":
            self._console.print(f"The report comment on pull request #{number} was {done}.")

    def show_results(
        self, revision_range: str, commits: list[CheckedCommit], rules: str | None
    ) -> None:
        failed = [commit for commit in commits if commit.problem is not None]

        if not commits:
            self._console.print(f"No commits in {revision_range}: nothing to check.")
            return

        for commit in failed:
            self._console.print(
                f"[red]✗ {commit.short_hash}[/red] {commit.subject}",
                highlight=False,
                markup=True,
                soft_wrap=True,
            )
            self._console.print(f"  {commit.problem}", soft_wrap=True, highlight=False)

        source = f" (rules from {rules})" if rules else ""

        if failed:
            self._console.print(
                f"[red]✗ {some_break(len(failed), len(commits))} the rules{source}.[/red]",
                highlight=False,
            )
        else:
            self._console.print(
                f"[green]✓ {all_follow(len(commits))} the rules{source}.[/green]",
                highlight=False,
            )
