from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CheckedCommit:
    """One commit of `diffsage check-commits`: its message checked against the rules."""

    hash: str
    subject: str
    # Why the message breaks the rules; None when it follows them.
    problem: str | None = None

    @property
    def short_hash(self) -> str:
        return self.hash[:7]


def all_follow(total: int) -> str:
    """'1 commit follows' or 'All 3 commits follow'."""

    return "1 commit follows" if total == 1 else f"All {total} commits follow"


def some_break(failed: int, total: int) -> str:
    """'1 commit breaks', '1 of 3 commits breaks' or '2 of 3 commits break'."""

    if total == 1:
        return "1 commit breaks"

    return f"{failed} of {total} commits {'breaks' if failed == 1 else 'break'}"
