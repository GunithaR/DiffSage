from pathlib import Path

import pytest

from diffsage.models.hooks import HookAction, HookChange
from diffsage.ui.hooks_view import HooksView

PATH = Path("/repo/.git/hooks/commit-msg")


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        (HookAction.INSTALLED, f"✓ Installed commit-msg: {PATH}"),
        (HookAction.UPDATED, f"✓ Updated commit-msg: {PATH}"),
        (HookAction.UNCHANGED, f"✓ commit-msg is already installed: {PATH}"),
        (
            HookAction.KEPT_EXISTING,
            f"✓ Installed commit-msg: {PATH}. The hook that was there is kept as "
            "commit-msg.pre-diffsage and still runs first.",
        ),
        (HookAction.REMOVED, f"✓ Removed commit-msg: {PATH}"),
        (
            HookAction.RESTORED,
            f"✓ Removed commit-msg: {PATH}. The hook that was there before is back.",
        ),
        (HookAction.NOT_INSTALLED, "commit-msg was not installed, so there was nothing to remove."),
        (
            HookAction.LEFT_ALONE,
            f"! commit-msg was not written by DiffSage, so it was left alone: {PATH}",
        ),
    ],
)
def test_every_change_has_a_message(capsys, action, expected) -> None:
    HooksView().show_changes([HookChange("commit-msg", PATH, action)])

    assert capsys.readouterr().out.strip() == expected
