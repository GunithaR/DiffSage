"""Whether the prepare-commit-msg hook drafts a message.

Off anywhere wins: DIFFSAGE_DRAFT=off for one commit, `[hooks] draft = false` in the
global config file for one person, or in the repository's .diffsage.toml for everyone
(a company that sends no code to an AI). Nothing turns it back on over another place's
"off". Only the draft is switched off; the commit-msg check always runs.
"""

import os
from dataclasses import dataclass

from diffsage.config.file_loader import load_hooks_section
from diffsage.config.paths import display_path, get_global_config_path, get_local_config_path
from diffsage.exceptions import ConfigError

DRAFT_VARIABLE = "DIFFSAGE_DRAFT"
_OFF = {"off", "false", "0", "no"}
_ON = {"on", "true", "1", "yes"}


@dataclass(frozen=True, slots=True)
class DraftSwitch:
    enabled: bool
    # Where it was set: "default", a config file or DIFFSAGE_DRAFT.
    source: str


def draft_switch() -> DraftSwitch:
    switch = DraftSwitch(True, "default")
    local_path = get_local_config_path()

    for path in (get_global_config_path(), local_path):
        if path is None or not path.exists():
            continue

        draft = load_hooks_section(path).draft

        if draft is not None and switch.enabled:
            source = path.name if path == local_path else display_path(path)
            switch = DraftSwitch(draft, source)

    value = os.environ.get(DRAFT_VARIABLE)

    if value is not None:
        setting = value.strip().lower()

        if setting not in _OFF | _ON:
            raise ConfigError(
                f"Invalid environment variable {DRAFT_VARIABLE}: use off to turn the draft "
                f"off (got {value!r})."
            )

        if setting in _OFF and switch.enabled:
            switch = DraftSwitch(False, DRAFT_VARIABLE)

    return switch
