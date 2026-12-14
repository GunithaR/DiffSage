import typer

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import JsonOption
from diffsage.config.paths import get_log_file_path
from diffsage.logging.logger import get_logger
from diffsage.services.doctor_service import DoctorService
from diffsage.ui.doctor_view import DoctorView
from diffsage.ui.json_output import emit

logger = get_logger(__name__)


@handle_command_errors("doctor")
def doctor(json_output: JsonOption = False) -> None:
    """Run environment diagnostics"""

    logger.info("Running doctor command.")

    service = DoctorService()
    view = DoctorView()

    report = service.run()

    if json_output:
        emit(
            {
                "ok": report.ok,
                "checks": [check.model_dump(mode="json") for check in report.checks],
                "python_version": report.python_version,
                "virtual_environment": report.virtual_environment,
                "settings": {
                    "provider": report.provider,
                    "max_output_tokens": report.max_output_tokens,
                    "max_diff_characters": report.max_diff_characters,
                    "timeout": report.timeout,
                    "max_retries": report.max_retries,
                    "log_level": report.log_level,
                },
                "configuration_error": report.configuration_error,
                "log_file": str(get_log_file_path()),
            }
        )
    else:
        view.show_report(report)

    # Usable as a CI pre-flight check: non-zero, with the code of the first problem.
    if report.exit_code:
        raise typer.Exit(report.exit_code)
