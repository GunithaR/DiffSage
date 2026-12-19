from collections.abc import Iterator
from contextlib import contextmanager

from diffsage.models.hooks import HookAction, HookChange
from diffsage.services.hook_service import KEPT_HOOK_SUFFIX
from diffsage.ui.base import BaseView


def _describe(change: HookChange) -> str:
    name, path = change.name, change.path

    match change.action:
        case HookAction.INSTALLED:
            return f"✓ Installed {name}: {path}"
        case HookAction.UPDATED:
            return f"✓ Updated {name}: {path}"
        case HookAction.UNCHANGED:
            return f"✓ {name} is already installed: {path}"
        case HookAction.KEPT_EXISTING:
            return (
                f"✓ Installed {name}: {path}. The hook that was there is kept as "
                f"{name}{KEPT_HOOK_SUFFIX} and still runs first."
            )
        case HookAction.REMOVED:
            return f"✓ Removed {name}: {path}"
        case HookAction.RESTORED:
            return f"✓ Removed {name}: {path}. The hook that was there before is back."
        case HookAction.NOT_INSTALLED:
            return f"{name} was not installed, so there was nothing to remove."
        case HookAction.LEFT_ALONE:
            return f"! {name} was not written by DiffSage, so it was left alone: {path}"


class HooksView(BaseView):
    @contextmanager
    def drafting(self) -> Iterator[None]:
        with self._console.status("DiffSage is drafting the commit message..."):
            yield

    def show_drafted(self) -> None:
        self._console.print(
            "✓ DiffSage drafted the commit message. Change it as you like in the editor."
        )

    def show_draft_failed(self, reason: str) -> None:
        self.show_warning(
            f"DiffSage could not draft a commit message: {reason} Write the message "
            "yourself; the commit is not affected."
        )

    def show_changes(self, changes: list[HookChange]) -> None:
        for change in changes:
            message = _describe(change)

            if change.action is HookAction.LEFT_ALONE:
                self._console.print(f"[yellow]{message}[/yellow]", soft_wrap=True)
            else:
                self._console.print(message, soft_wrap=True, highlight=False)
