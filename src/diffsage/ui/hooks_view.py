from diffsage.models.hooks import HookAction, HookChange
from diffsage.services.hook_service import KEPT_HOOK_SUFFIX
from diffsage.ui.base import BaseView

# The same colours as the other commands: green done, yellow attention, dim no change.
_STYLES = {
    HookAction.NOT_INSTALLED: "dim",
    HookAction.UNCHANGED: "dim",
    HookAction.LEFT_ALONE: "yellow",
}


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
    def show_drafted(self) -> None:
        self._console.print(
            "[green]✓ Commit message drafted.[/green] [dim]Opening your editor: keep it, "
            "change it, or delete it to cancel the commit.[/dim]"
        )

    def show_accepted(self) -> None:
        self._console.print("[green]✓ Commit message follows Conventional Commits.[/green]")

    def show_draft_failed(self, reason: str) -> None:
        self.show_warning(
            f"DiffSage could not draft a commit message: {reason} Write the message "
            "yourself; the commit is not affected."
        )

    def show_hook_failed(self, hook: str, reason: str) -> None:
        unchecked = ", unchecked" if hook == "commit-msg" else ""
        self.show_warning(
            f"DiffSage's {hook} hook failed: {reason.rstrip('.')}. The commit goes "
            f"ahead{unchecked}."
        )

    def show_changes(self, changes: list[HookChange]) -> None:
        for change in changes:
            style = _STYLES.get(change.action, "green")
            # Paths are printed as given: no wrapping, and no highlighting of their parts.
            self._console.print(
                _describe(change), style=style, soft_wrap=True, highlight=False, markup=False
            )
