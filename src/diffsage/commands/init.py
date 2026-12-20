from diffsage.commands.error_handler import handle_command_errors
from diffsage.config.paths import find_repository_root
from diffsage.services.init_service import write_starter_file
from diffsage.ui.init_view import InitView


@handle_command_errors("init")
def init() -> None:
    """Write a commented .diffsage.toml with the team commit rules, ready to uncomment."""

    InitView().show_created(write_starter_file(find_repository_root()))
