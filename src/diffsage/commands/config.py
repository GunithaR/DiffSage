import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

import typer
from typer.core import TyperCommand

from diffsage.commands.error_handler import handle_command_errors
from diffsage.commands.options import (
    BaseUrlOverride,
    JsonOption,
    MaxRetriesOverride,
    ModelOverride,
    ProfileOverride,
    ProviderOverride,
    TimeoutOverride,
    command_line_overrides,
)
from diffsage.config.draft import draft_switch
from diffsage.config.loader import load_settings, load_settings_or_defaults
from diffsage.config.policy import resolve_commit_policy
from diffsage.config.resolver import configuration_sources, resolve_config_path, setting_origins
from diffsage.config.schema import CONFIG_KEYS, PERSONAL_KEY_REASON, PERSONAL_KEYS
from diffsage.config.scope import ConfigScope
from diffsage.exceptions import ConfigError, UsageError
from diffsage.logging.logger import get_logger
from diffsage.models.config import ConfigOrigin, ConfigSources
from diffsage.services.config_service import ConfigService
from diffsage.storage.config_repository import ConfigRepository
from diffsage.ui.config_view import ConfigView
from diffsage.ui.json_output import emit

logger = get_logger(__name__)

app = typer.Typer(help="DiffSage configuration", invoke_without_command=False)

READ_LOCAL_HELP = "Read the repository's .diffsage.toml directly, instead of the resolved values."
READ_GLOBAL_HELP = "Read your user-wide config file directly, instead of the resolved values."


_NEGATIVE_NUMBER = re.compile(r"^-\d+(\.\d+)?$")


class _AcceptsNegativeNumbers(TyperCommand):
    """Read a negative number such as -5 as a value, not as an unknown option.

    Click treats every argument starting with "-" as an option, so `config set timeout -5`
    failed with "No such option: -5" before the value could be validated. Negative
    numbers are moved behind "--" (end of options), where Click reads them as arguments;
    options and the key keep their order in front, so misspelled options are still
    reported as unknown options.
    """

    # ctx is only passed on; its type is Click's Context, which Typer vendors privately.
    def parse_args(self, ctx: Any, args: list[str]) -> list[str]:
        if "--" not in args:
            numbers = [arg for arg in args if _NEGATIVE_NUMBER.match(arg)]

            if numbers:
                rest = [arg for arg in args if not _NEGATIVE_NUMBER.match(arg)]
                args = [*rest, "--", *numbers]

        return super().parse_args(ctx, args)


def _path(path: Path | None) -> str | None:
    return str(path) if path is not None else None


def _sources_json(sources: ConfigSources) -> dict[str, object]:
    """Where the resolved values came from, for --json (full paths, not ~-shortened)."""

    return {
        "global": _path(sources.global_file),
        "local": _path(sources.local_file),
        "environment": sources.environment,
        "command_line": sources.command_line,
    }


def _check_overrides(command_line: dict[str, Any], *, local: bool, global_: bool) -> None:
    if command_line and (local or global_):
        raise UsageError(
            "Configuration overrides preview the resolved configuration; they cannot be "
            "combined with --local or --global."
        )


def _resolve_scope(*, local: bool, global_: bool) -> ConfigScope:
    if local and global_:
        raise ConfigError("Cannot specify both --local and --global.")

    if local:
        return ConfigScope.LOCAL

    return ConfigScope.GLOBAL


@app.command("list")
@handle_command_errors("config list")
def list_config(
    local: bool = typer.Option(False, "--local", help=READ_LOCAL_HELP),
    global_: bool = typer.Option(False, "--global", help=READ_GLOBAL_HELP),
    json_output: JsonOption = False,
    provider: ProviderOverride = None,
    model: ModelOverride = None,
    base_url: BaseUrlOverride = None,
    profile: ProfileOverride = None,
    timeout: TimeoutOverride = None,
    max_retries: MaxRetriesOverride = None,
) -> None:
    """List the current DiffSage configuration."""

    command_line = command_line_overrides(
        provider=provider,
        model=model,
        base_url=base_url,
        profile=profile,
        timeout=timeout,
        max_retries=max_retries,
    )
    _check_overrides(command_line, local=local, global_=global_)

    view = ConfigView()

    # Reading a file directly must work even when the configuration is broken.
    settings = load_settings_or_defaults() if local or global_ else load_settings(command_line)
    scope = _resolve_scope(
        local=local,
        global_=global_,
    )

    if local or global_:
        path = resolve_config_path(scope)

        repository = ConfigRepository(path)
        service = ConfigService(settings, repository)
        raw = service.get_configuration_raw()

        if json_output:
            emit({"ok": True, "scope": scope.value, "path": str(path), "values": asdict(raw)})
            return

        view.show_path(path)
        view.show_configuration(raw)
        return

    service = ConfigService(settings)
    sources = configuration_sources(command_line)
    report = service.get_configuration()

    if json_output:
        emit(
            {
                "ok": True,
                "scope": "resolved",
                "values": asdict(report),
                "sources": _sources_json(sources),
            }
        )
        return

    view.show_sources(sources)
    view.show_configuration(report)


@app.command("show")
@handle_command_errors("config show")
def show_config(
    provider: ProviderOverride = None,
    model: ModelOverride = None,
    base_url: BaseUrlOverride = None,
    profile: ProfileOverride = None,
    timeout: TimeoutOverride = None,
    max_retries: MaxRetriesOverride = None,
) -> None:
    """Show every setting and commit rule in effect here, and where each one came from."""

    command_line = command_line_overrides(
        provider=provider,
        model=model,
        base_url=base_url,
        profile=profile,
        timeout=timeout,
        max_retries=max_retries,
    )
    report = asdict(ConfigService(load_settings(command_line)).get_configuration())
    origins = setting_origins(command_line)
    rules = resolve_commit_policy()

    view = ConfigView()
    view.show_origins(
        "Settings", [ConfigOrigin(key, report[key], origins[key]) for key in CONFIG_KEYS]
    )
    view.show_origins(
        "Commit Rules",
        [
            ConfigOrigin(key, value, rules.origins.get(key, "default"))
            for key, value in asdict(rules.policy).items()
            if key != "source"
        ],
    )

    switch = draft_switch()
    view.show_origins("Hooks", [ConfigOrigin("draft", switch.enabled, switch.source)])

    if rules.unsupported:
        view.show_unsupported_commitlint_rules(rules.unsupported)


@app.command("get")
@handle_command_errors("config get")
def get_config(
    key: str,
    local: bool = typer.Option(False, "--local", help=READ_LOCAL_HELP),
    global_: bool = typer.Option(False, "--global", help=READ_GLOBAL_HELP),
    json_output: JsonOption = False,
    provider: ProviderOverride = None,
    model: ModelOverride = None,
    base_url: BaseUrlOverride = None,
    profile: ProfileOverride = None,
    timeout: TimeoutOverride = None,
    max_retries: MaxRetriesOverride = None,
) -> None:
    """Get the value of a DiffSage configuration."""

    command_line = command_line_overrides(
        provider=provider,
        model=model,
        base_url=base_url,
        profile=profile,
        timeout=timeout,
        max_retries=max_retries,
    )
    _check_overrides(command_line, local=local, global_=global_)

    view = ConfigView()

    # Reading a file directly must work even when the configuration is broken.
    settings = load_settings_or_defaults() if local or global_ else load_settings(command_line)

    if local or global_:
        scope = _resolve_scope(
            local=local,
            global_=global_,
        )

        path = resolve_config_path(scope)
        repository = ConfigRepository(path)
        service = ConfigService(settings, repository)

        report = service.get_configuration_value_raw(key.strip().lower())

        if json_output:
            emit(
                {
                    "ok": True,
                    "scope": scope.value,
                    "path": str(path),
                    "key": report.key,
                    "value": report.value,
                }
            )
            return

        view.show_path(path)
        view.show_value(report)
        return

    service = ConfigService(settings)
    report = service.get_value(key.strip().lower())
    sources = configuration_sources(command_line)

    if json_output:
        emit(
            {
                "ok": True,
                "scope": "resolved",
                "key": report.key,
                "value": report.value,
                "sources": _sources_json(sources),
            }
        )
        return

    view.show_sources(sources)
    view.show_value(report)


@app.command("set", cls=_AcceptsNegativeNumbers)
@handle_command_errors("config set")
def set_config(
    key: str,
    value: str,
    local: bool = typer.Option(False, "--local", help="Write to the repository's .diffsage.toml."),
    global_: bool = typer.Option(
        False, "--global", help="Write to your user-wide config file (the default)."
    ),
) -> None:
    """Set the value of a DiffSage configuration."""

    view = ConfigView()

    # Writing must work even when the configuration is broken, so it can be repaired.
    settings = load_settings_or_defaults()

    scope = _resolve_scope(local=local, global_=global_)
    key = key.strip().lower()

    if scope is ConfigScope.LOCAL and key in PERSONAL_KEYS:
        raise ConfigError(
            f"{key} cannot be set in .diffsage.toml: {PERSONAL_KEY_REASON.format(key=key)}"
        )

    path = resolve_config_path(scope)
    repository = ConfigRepository(path)

    service = ConfigService(settings, repository)

    report = service.set_value(key, value)

    view.show_success(f"{scope.value.capitalize()} configuration updated.")
    view.show_path(path)
    view.show_configuration(report)


@app.command("unset")
@handle_command_errors("config unset")
def unset_config(
    key: str,
    local: bool = typer.Option(
        False, "--local", help="Remove from the repository's .diffsage.toml."
    ),
    global_: bool = typer.Option(
        False, "--global", help="Remove from your user-wide config file (the default)."
    ),
) -> None:
    """Remove a DiffSage configuration value."""

    view = ConfigView()

    # Writing must work even when the configuration is broken, so it can be repaired.
    settings = load_settings_or_defaults()

    scope = _resolve_scope(local=local, global_=global_)
    path = resolve_config_path(scope)
    repository = ConfigRepository(path)

    service = ConfigService(settings, repository)

    report = service.unset_value(key.strip().lower())

    view.show_success(f"{scope.value.capitalize()} configuration removed.")
    view.show_path(path)
    view.show_configuration(report)
