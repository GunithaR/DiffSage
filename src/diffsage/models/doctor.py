from enum import StrEnum

from pydantic import BaseModel, Field

from diffsage.exit_codes import ExitCode


class CheckStatus(StrEnum):
    OK = "ok"
    WARNING = "warning"
    ERROR = "error"


class DoctorCheck(BaseModel):
    """One diagnostic: what was checked, how it went, and how to fix it."""

    name: str
    status: CheckStatus
    detail: str
    fix: str | None = None
    # Exit code `diffsage doctor` uses when this check is an error; not part of --json.
    exit_code: int = Field(default=ExitCode.ERROR, exclude=True)


class DoctorReport(BaseModel):
    python_version: str
    virtual_environment: bool
    checks: list[DoctorCheck]
    provider: str
    max_output_tokens: int
    max_diff_characters: int
    timeout: int
    max_retries: int
    log_level: str
    configuration_error: str | None = None

    @property
    def ok(self) -> bool:
        """True when nothing is broken; warnings are allowed."""

        return all(check.status is not CheckStatus.ERROR for check in self.checks)

    @property
    def exit_code(self) -> int:
        """0, or the exit code of the first failed check."""

        for check in self.checks:
            if check.status is CheckStatus.ERROR:
                return check.exit_code

        return ExitCode.OK
