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
        emit({"ok": True, **report.model_dump(), "log_file": str(get_log_file_path())})
        return

    view.show_report(report)
