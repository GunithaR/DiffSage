from diffsage.config.paths import display_path
from diffsage.services.init_service import StarterFile
from diffsage.ui.base import BaseView


class InitView(BaseView):
    def show_created(self, starter: StarterFile) -> None:
        self._console.print(
            f"[green]✓ Created {display_path(starter.path)}[/green]",
            highlight=False,
            soft_wrap=True,
        )

        if starter.commitlint_config is not None:
            self._console.print(
                f"[dim]The commit rules come from {starter.commitlint_config}; the file "
                "offers only the ticket and breaking-change rules.[/dim]"
            )

        self._console.print(
            "Next: uncomment the rules your team wants, check them with "
            "[bold]diffsage config show[/bold], and commit the file. "
            "[bold]diffsage hooks install[/bold] applies them in every git commit.",
            soft_wrap=True,
        )
