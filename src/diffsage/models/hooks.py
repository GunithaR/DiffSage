from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class HookAction(StrEnum):
    """What `diffsage hooks install` or `uninstall` did to one hook file."""

    INSTALLED = "installed"
    # DiffSage's hook was there already and was rewritten (for example, a new interpreter).
    UPDATED = "updated"
    UNCHANGED = "unchanged"
    # Another hook was in the way: it was renamed to <hook>.pre-diffsage and still runs first.
    KEPT_EXISTING = "kept existing"
    REMOVED = "removed"
    # Uninstall put the hook DiffSage had kept back in its place.
    RESTORED = "restored"
    NOT_INSTALLED = "not installed"
    # Uninstall found a hook DiffSage did not write and left it alone.
    LEFT_ALONE = "left alone"


@dataclass(frozen=True, slots=True)
class HookChange:
    name: str
    path: Path
    action: HookAction
