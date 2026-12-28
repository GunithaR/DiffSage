from pathlib import Path

from rich.panel import Panel
from rich.table import Table

from diffsage.config.paths import display_path
from diffsage.models.config import (
    ConfigOrigin,
    ConfigReport,
    ConfigSources,
    ConfigValueReport,
    RawConfigReport,
)
from diffsage.ui.base import BaseView


def _shown(value: object) -> str:
    """A value as it would be written in a config file, or what its absence means."""

    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list | tuple):
        return ", ".join(str(item) for item in value) or "any"

    return str(value)


class ConfigView(BaseView):
    """Handles terminal rendering for the config command."""

    def show_origins(self, title: str, origins: list[ConfigOrigin]) -> None:
        table = Table(box=None, expand=False, padding=(0, 2, 0, 0), header_style="dim")
        table.add_column("Setting", no_wrap=True)
        table.add_column("Value", overflow="fold")
        table.add_column("From", overflow="fold")

        for origin in origins:
            # Values set somewhere stand out; built-in defaults are dimmed.
            style = "dim" if origin.source == "default" else ""
            table.add_row(origin.key, _shown(origin.value), origin.source, style=style)

        self._console.print(
            Panel(table, title=f"[bold cyan]{title}[/bold cyan]", expand=False), highlight=False
        )

    def show_unsupported_commitlint_rules(self, rules: list[str]) -> None:
        self._console.print(
            "[dim]commitlint rules DiffSage does not apply (commitlint still does): "
            f"{', '.join(rules)}[/dim]",
            soft_wrap=True,
        )

    def _display_value(self, value: str | int | None) -> str:
        if value is None:
            return "None"

        return str(value)

    def show_configuration(self, report: ConfigReport | RawConfigReport) -> None:
        table = Table(show_header=False, box=None, expand=False)

        table.add_row("Provider", self._display_value(report.provider))
        table.add_row("Model", self._display_value(report.model))
        table.add_row("Base URL", self._display_value(report.base_url))
        table.add_row("Credential Profile", self._display_value(report.credential_profile))
        table.add_row("Max Output Tokens", self._display_value(report.max_output_tokens))
        table.add_row("Max Diff Characters", self._display_value(report.max_diff_characters))
        table.add_row("Timeout", self._display_value(report.timeout))
        table.add_row("Max Retries", self._display_value(report.max_retries))
        table.add_row("Log Level", self._display_value(report.log_level))

        self._console.print(
            Panel(
                table,
                title="[bold cyan]DiffSage Configuration[/bold cyan]",
                expand=False,
            )
        )

    def show_value(self, report: ConfigValueReport) -> None:
        self._console.print(
            Panel(
                self._display_value(report.value),
                title=f"[bold cyan]{report.key.replace('_', ' ').title()}[/bold cyan]",
                expand=False,
            )
        )

    def show_success(self, message: str) -> None:
        self._console.print()
        self._console.print(f"[bold green]✓ {message}[bold green]")
        self._console.print()

    def show_sources(self, sources: ConfigSources) -> None:
        table = Table(show_header=False, box=None, expand=False, padding=(0, 2, 0, 0))
        table.add_column(no_wrap=True)
        # Paths wrap instead of being truncated with "…", so they can always be read in full.
        table.add_column(overflow="fold")

        table.add_row("defaults", "built-in")

        if sources.global_file is not None:
            table.add_row("global", display_path(sources.global_file))

        if sources.local_file is not None:
            table.add_row("local", display_path(sources.local_file))

        if sources.environment:
            table.add_row("environment", ", ".join(sources.environment))

        if sources.command_line:
            table.add_row("command line", ", ".join(sources.command_line))

        self._console.print("[dim]Sources (later entries override earlier ones):[/]")
        self._console.print(table)
        self._console.print()

    def show_path(self, path: Path) -> None:
        display = str(path).replace(str(Path.home()), "~")

        self._console.print("[dim]Location:[/]")
        self._console.print(
            f"[cyan]{display}[/]",
            no_wrap=True,
        )
        self._console.print()
