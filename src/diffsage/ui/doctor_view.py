import typer

from diffsage.config.paths import get_log_file_path
from diffsage.models.doctor import CheckStatus, DoctorReport

ICONS = {CheckStatus.OK: "✓", CheckStatus.WARNING: "!", CheckStatus.ERROR: "✗"}


class DoctorView:
    def show_report(self, report: DoctorReport) -> None:
        typer.echo()
        typer.echo("DiffSage Doctor")
        typer.echo()

        width = max(len(check.name) for check in report.checks)

        for check in report.checks:
            typer.echo(f"{ICONS[check.status]} {check.name:<{width}} : {check.detail}")

            if check.fix and check.status is not CheckStatus.OK:
                typer.echo(f"  {'':<{width}}   {check.fix}")

        typer.echo()
        typer.echo(f"Python         : {report.python_version}")
        typer.echo(f"Virtual Env.   : {'Active' if report.virtual_environment else 'Not active'}")
        typer.echo()

        if report.configuration_error is not None:
            typer.echo("Built-in defaults are shown below because the configuration is invalid.")
            typer.echo()

        typer.echo(f"Provider       : {report.provider}")
        typer.echo(f"Output Tokens  : {report.max_output_tokens}")
        typer.echo(f"Diff Characters: {report.max_diff_characters}")
        typer.echo(f"Timeout        : {report.timeout}")
        typer.echo(f"Max Retries    : {report.max_retries}")
        typer.echo(f"Log Level      : {report.log_level}")
        typer.echo(f"Diffsage Log   : {get_log_file_path()}")
        typer.echo()

        if report.ok:
            typer.echo(
                "No problems found."
                if all(check.status is CheckStatus.OK for check in report.checks)
                else "No problems that stop DiffSage; see the warnings above."
            )
        else:
            typer.echo("DiffSage cannot work until the problems marked ✗ are fixed.")
